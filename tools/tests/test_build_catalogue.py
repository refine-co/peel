"""Tests for build_catalogue.py.  python3 -m unittest discover -s tools/tests"""

import datetime
import json
import pathlib
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent))
import build_catalogue as bc  # noqa: E402


def listing(n: int, pad: int = 0) -> str:
    items = [{"id": f"item-{i}", "thumb": "x" * pad} for i in range(n)]
    return json.dumps({"v": 1, "categories": [], "items": items}) + "\n"


class CatalogueGuard(unittest.TestCase):
    def test_limits_match_the_app(self):
        # Catalogue.MAX_ITEMS and PackDownloader.MAX_CATALOGUE_BYTES at 2.5.21 (vc71).
        self.assertEqual(bc.MAX_ITEMS, 120)
        self.assertEqual(bc.MAX_BYTES, 524_288)

    def test_a_list_at_the_limit_passes_unchanged(self):
        text = listing(120)
        self.assertIs(bc.within_limits("catalogue.json", text), text)

    def test_121_items_is_refused(self):
        with self.assertRaises(SystemExit) as e:
            bc.within_limits("catalogue.json", listing(121))
        self.assertIn("121 items", str(e.exception))

    def test_one_byte_over_512_kib_is_refused(self):
        base = len(listing(1).encode())
        exact = listing(1, pad=bc.MAX_BYTES - base)
        self.assertEqual(len(exact.encode()), bc.MAX_BYTES)
        bc.within_limits("catalogue.json", exact)
        with self.assertRaises(SystemExit) as e:
            bc.within_limits("catalogue.json", listing(1, pad=bc.MAX_BYTES - base + 1))
        self.assertIn("524,289 bytes", str(e.exception))

    def test_bytes_are_counted_as_utf8_not_characters(self):
        # A title with non-ASCII letters is more bytes than characters; the app counts bytes.
        text = json.dumps({"v": 1, "items": [{"id": "é" * 300_000}]}, ensure_ascii=False)
        self.assertLess(len(text), bc.MAX_BYTES)
        with self.assertRaises(SystemExit):
            bc.within_limits("catalogue.json", text)

    def test_the_live_list_is_within_the_limits(self):
        live = (bc.SITE / "catalogue.json").read_text()
        bc.within_limits("catalogue.json", live)


def overlay(n: int, pad: int = 0, needs: int = 50) -> list[dict]:
    return [{"id": f"item-{i}", "needs": needs, "thumb": "x" * pad} for i in range(n)]


def dump(items: list[dict]) -> str:
    return json.dumps({"v": 1, "categories": [], "items": items}) + "\n"


class TwoLists(unittest.TestCase):
    def test_second_list_limits_match_2_5_22(self):
        # CatalogueStore.MAX_ITEMS and PackDownloader.MAX_CATALOGUE_BYTES in 2.5.22 (vc72).
        self.assertEqual(bc.MAX_ITEMS_2, 300)
        self.assertEqual(bc.MAX_BYTES_2, 2 * 1024 * 1024)
        self.assertEqual(bc.LAST_FIRST_LIST_BUILD, 71)

    def test_a_list_that_fits_is_kept_whole(self):
        kept, out = bc.first_list(overlay(80), dump)
        self.assertEqual(len(kept), 80)
        self.assertEqual(out, [])

    def test_the_first_list_is_cut_from_the_end_to_120(self):
        items = overlay(170)
        kept, out = bc.first_list(items, dump)
        self.assertEqual(kept, items[:120])
        self.assertEqual(out, items[120:])
        bc.within_limits("catalogue.json", dump(kept))
        bc.within_limits("catalogue-2.json", dump(items), bc.MAX_ITEMS_2, bc.MAX_BYTES_2)

    def test_the_first_list_is_cut_to_512_kib(self):
        items = overlay(110, pad=5400)          # about 5.4 KB an entry, as measured on the live list
        kept, out = bc.first_list(items, dump)
        self.assertLess(len(kept), 110)
        self.assertEqual(kept + out, items)
        self.assertLessEqual(len(dump(kept).encode()), bc.MAX_BYTES)
        self.assertGreater(len(dump(kept + out[:1]).encode()), bc.MAX_BYTES)

    def test_items_only_a_newer_build_can_open_are_left_out_first(self):
        items = overlay(3)
        items[1]["needs"] = 72
        kept, out = bc.first_list(items, dump)
        self.assertEqual([i["id"] for i in kept], ["item-0", "item-2"])
        self.assertEqual([i["id"] for i in out], ["item-1"])

    def test_the_second_list_refuses_301(self):
        with self.assertRaises(SystemExit):
            bc.within_limits("catalogue-2.json", dump(overlay(301)), bc.MAX_ITEMS_2, bc.MAX_BYTES_2)


D = datetime.date


class NewYearOccasion(unittest.TestCase):
    def lead(self, day):
        return bc.occasion_order(day)[0]

    def test_new_year_is_a_festival(self):
        self.assertEqual(bc.OCCASION_DAYS["new-year"], (1, 1))
        self.assertEqual(bc.OCCASION_WINDOW["new-year"], (7, 3))
        self.assertEqual(bc.CATEGORIES_OF["new-year"], ["festivals"])
        self.assertIn("new-year", bc.RUNS)
        # category_order raised KeyError for an occasion missing from CATEGORIES_OF.
        for day in (D(2026, 12, 28), D(2027, 1, 1), D(2027, 6, 1)):
            bc.category_order(day)

    def test_christmas_leads_through_boxing_day(self):
        for day in (D(2026, 12, 20), D(2026, 12, 25), D(2026, 12, 26)):
            self.assertEqual(self.lead(day), "christmas", day)
        # New Year is in season from 25 Dec, behind Christmas.
        self.assertEqual(bc.occasion_order(D(2026, 12, 25))[:2], ["christmas", "new-year"])

    def test_new_year_leads_from_27_dec_to_2_jan_with_christmas_second(self):
        day = D(2026, 12, 27)
        while day <= D(2027, 1, 2):
            self.assertEqual(bc.occasion_order(day)[:2], ["new-year", "christmas"], day)
            day += datetime.timedelta(days=1)

    def test_after_christmas_leaves_season(self):
        self.assertEqual(bc.occasion_order(D(2027, 1, 3))[:2], ["new-year", "year-round"])
        self.assertEqual(bc.occasion_order(D(2027, 1, 4))[:2], ["new-year", "year-round"])
        self.assertEqual(self.lead(D(2027, 1, 5)), "year-round")

    def test_new_year_is_below_year_round_before_its_season(self):
        order = bc.occasion_order(D(2026, 12, 17))
        self.assertLess(order.index("year-round"), order.index("new-year"))

    def test_same_hand_over_the_next_year(self):
        self.assertEqual(self.lead(D(2027, 12, 26)), "christmas")
        self.assertEqual(self.lead(D(2027, 12, 27)), "new-year")

    def test_what_else_the_rule_moves(self):
        # Tech #23: Deepavali hands over the day after India's date, Halloween hands over on 2 Nov.
        self.assertEqual(self.lead(D(2027, 10, 29)), "deepavali")
        self.assertEqual(self.lead(D(2027, 10, 30)), "halloween")
        self.assertEqual(self.lead(D(2027, 11, 2)), "christmas")
        self.assertEqual(self.lead(D(2026, 11, 9)), "deepavali")
        self.assertEqual(self.lead(D(2026, 11, 10)), "christmas")
        # Nothing moves on the festival days themselves.
        self.assertEqual(self.lead(D(2026, 11, 8)), "deepavali")
        self.assertEqual(self.lead(D(2027, 10, 28)), "deepavali")


class NoNewFreePacks(unittest.TestCase):
    """Yow, 30 Nov 2026: "no more free pack from now on"; "Dayleaf stays free"."""

    def test_a_new_pack_left_out_of_paid_ids_is_refused(self):
        self.assertEqual(bc.free_but_new([{"id": "not-yet-priced", "kind": "pack"}]), ["not-yet-priced"])

    def test_a_new_scene_left_out_of_paid_ids_is_refused(self):
        # Was snowy-lighthouse until 2 Dec 2026, when that scene was published paid.
        self.assertEqual(bc.free_but_new([{"id": "not-yet-priced-scene", "kind": "scene"}]), ["not-yet-priced-scene"])

    def test_a_paid_pack_passes(self):
        self.assertEqual(bc.free_but_new([{"id": "caught", "kind": "pack"}]), [])

    def test_packs_already_free_stay_free(self):
        self.assertEqual(bc.free_but_new([{"id": "merry-bright", "kind": "pack"},
                                          {"id": "christmas-eve", "kind": "scene"}]), [])

    def test_dayleaf_pages_stay_free(self):
        self.assertEqual(bc.free_but_new([{"id": "new-year-fireworks", "kind": "template"}]), [])

    def test_the_christmas_run_is_sold_and_vaulted(self):
        run = ["merry-everything", "countdown", "secret-santa", "santa-off-duty", "tropical-christmas",
               "dear-santa", "black-cat-christmas", "christmas-pup", "wrapping-fail", "christmas-eve-mouse",
               "thank-you-bear", "sweater-weather", "snowman-friends", "cocoa-and-cookies", "after-christmas"]
        for pack_id in run:
            self.assertIn(pack_id, bc.PAID_IDS)
            self.assertGreaterEqual(bc.NEEDS_BY_ID[pack_id], 50)
            self.assertRegex(bc.VAULT[pack_id], r"^[a-z0-9]{10}$")
        tokens = list(bc.VAULT.values())
        self.assertEqual(len(tokens), len(set(tokens)))

    XMAS9 = ["christmas-morning", "snowy-lighthouse", "cocoa-cafe", "beach-christmas", "toy-shop-after-hours",
             "sledding-hill", "reindeer-stable", "tree-farm-at-dusk", "north-pole-post-office"]

    def test_the_nine_christmas_scenes_are_sold(self):
        """2 Dec 2026, Yow #358: the nine scenes ship paid, needs 50, filed under festivals."""
        for scene_id in self.XMAS9:
            self.assertIn(scene_id, bc.PAID_IDS)
            self.assertEqual(bc.NEEDS_BY_ID[scene_id], 50)
            self.assertEqual(bc.CATEGORY_BY_ID[scene_id], "festivals")
            self.assertIn(scene_id, bc.RUNS["christmas"])
        self.assertEqual(bc.free_but_new([{"id": i, "kind": "scene"} for i in self.XMAS9]), [])

    def test_the_built_lists_carry_the_nine_as_paid(self):
        listed = json.loads((bc.SITE / "catalogue-2.json").read_text())["items"]
        by_id = {e["id"]: e for e in listed}
        for scene_id in self.XMAS9:
            e = by_id[scene_id]
            self.assertEqual((e["kind"], e.get("paid"), e["needs"], e.get("category")),
                             ("scene", True, 50, "festivals"), scene_id)
        for e in json.loads((bc.SITE / "catalogue.json").read_text())["items"]:
            if e["id"] in self.XMAS9:
                self.assertTrue(e.get("paid"), e["id"])

    def test_the_grandfathered_list_is_not_also_sold(self):
        self.assertEqual(bc.FREE_BEFORE_30_NOV_2026 & bc.PAID_IDS, frozenset())



class ThumbSize(unittest.TestCase):
    """Peel 2.5.22 drops an item whose thumb string is over Catalogue.MAX_THUMB_CHARS (64 KiB of
    base64 characters, not picture bytes). The build refuses one at or over it instead."""

    def test_a_thumb_under_the_limit_passes_unchanged(self):
        thumb = "A" * (bc.MAX_THUMB_CHARS - 1)
        self.assertIs(bc.thumb_fits("x", thumb), thumb)

    def test_a_thumb_at_or_over_the_limit_is_refused(self):
        for n in (bc.MAX_THUMB_CHARS, bc.MAX_THUMB_CHARS + 1):
            with self.assertRaises(SystemExit) as caught:
                bc.thumb_fits("big-scene", "A" * n)
            self.assertIn("big-scene", str(caught.exception))
            self.assertIn(str(n), str(caught.exception))

    def test_the_limit_is_the_apps(self):
        self.assertEqual(bc.MAX_THUMB_CHARS, 64 * 1024)

    def test_scene_pictures_are_sharper_in_the_second_list_only(self):
        import base64, io
        from PIL import Image

        def longest_side(thumb):
            return max(Image.open(io.BytesIO(base64.b64decode(thumb))).size)

        second = json.loads((bc.SITE / "catalogue-2.json").read_text())["items"]
        first = json.loads((bc.SITE / "catalogue.json").read_text())["items"]
        scenes = [e for e in second if e["kind"] == "scene"]
        self.assertTrue(scenes)
        for e in second:
            self.assertLess(len(e["thumb"]), bc.MAX_THUMB_CHARS, e["id"])
            if e["kind"] == "scene":
                # Never enlarged: lantern-alley's own thumb is 269x360, so it stays 360.
                self.assertGreater(longest_side(e["thumb"]), bc.INLINE_MAX, e["id"])
                self.assertLessEqual(longest_side(e["thumb"]), bc.SCENE_INLINE_MAX_2, e["id"])
            else:
                self.assertLessEqual(longest_side(e["thumb"]), bc.INLINE_MAX, e["id"])
        for e in first:
            self.assertLessEqual(longest_side(e["thumb"]), bc.INLINE_MAX, e["id"])


if __name__ == "__main__":
    unittest.main()
