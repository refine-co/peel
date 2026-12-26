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
    return [{"id": f"item-{i}", "kind": "template", "needs": needs, "thumb": "x" * pad} for i in range(n)]


def dump(items: list[dict]) -> str:
    return json.dumps({"v": 1, "categories": [], "items": items}) + "\n"


class TwoLists(unittest.TestCase):
    def test_second_list_limits_match_2_5_22(self):
        # CatalogueStore.MAX_ITEMS and PackDownloader.MAX_CATALOGUE_BYTES in 2.5.22 (vc72).
        self.assertEqual(bc.MAX_ITEMS_2, 300)
        self.assertEqual(bc.MAX_BYTES_2, 2 * 1024 * 1024)
        self.assertEqual(bc.LAST_FIRST_LIST_BUILD, 71)

    def test_a_list_that_fits_is_kept_whole(self):
        kept, out = bc.first_list(overlay(80), dump, leave_out=[])
        self.assertEqual(len(kept), 80)
        self.assertEqual(out, [])

    def test_the_first_list_refuses_121_rather_than_cutting(self):
        # Nothing leaves the old list silently any more (general scenes §6a): the fix is a name.
        with self.assertRaises(SystemExit) as e:
            bc.first_list(overlay(121), dump, leave_out=[])
        self.assertIn("121 items", str(e.exception))
        self.assertIn("Name 1 more in OLD_LIST_LEAVE_OUT", str(e.exception))
        kept, out = bc.first_list(overlay(121), dump, leave_out=["item-7"])
        self.assertEqual(len(kept), 120)
        self.assertEqual([i["id"] for i in out], ["item-7"])

    def test_the_first_list_refuses_over_512_kib_rather_than_cutting(self):
        items = overlay(110, pad=5400)          # about 5.4 KB an entry, as measured on the live list
        with self.assertRaises(SystemExit) as e:
            bc.first_list(items, dump, leave_out=[])
        self.assertIn("bytes is over the 524,288", str(e.exception))

    def test_items_only_a_newer_build_can_open_are_left_out_first(self):
        items = overlay(3)
        items[1]["needs"] = 72
        kept, out = bc.first_list(items, dump, leave_out=[])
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

    G20_WAVE_1 = ["dragons-library", "cloud-whale-ferry", "wizards-kitchen", "capybara-hot-spring",
                  "moon-bakery", "underwater-tea-party", "mushroom-village", "floating-island-harbour",
                  "treehouse-town", "snail-caravan-market"]
    G20_WAVE_2 = ["rainy-night-noodle-stall", "bunny-burrow-dinner", "night-train-through-the-stars",
                  "hedgehog-apple-harvest", "frog-pond-orchestra", "bee-honey-mill", "starlight-observatory",
                  "cat-pirate-cove", "giant-flower-greenhouse", "paper-boat-canal-town"]

    def test_the_general_scenes_are_sold(self):
        """2 Dec 2026, Yow general scenes #44: ten paid scenes, needs 50, cosy, in Design's order."""
        for scene_id in self.G20_WAVE_1 + self.G20_WAVE_2:
            self.assertIn(scene_id, bc.PAID_IDS)
            self.assertEqual(bc.NEEDS_BY_ID[scene_id], 50)
            self.assertEqual(bc.CATEGORY_BY_ID[scene_id], "cosy")
        run = bc.RUNS["year-round"]
        both = self.G20_WAVE_1 + self.G20_WAVE_2
        self.assertEqual([i for i in run if i in both], both)
        self.assertEqual(bc.free_but_new([{"id": i, "kind": "scene"} for i in both]), [])

    def test_the_built_lists_carry_the_general_scenes_as_paid(self):
        second = {e["id"]: e for e in json.loads((bc.SITE / "catalogue-2.json").read_text())["items"]}
        first = {e["id"]: e for e in json.loads((bc.SITE / "catalogue.json").read_text())["items"]}
        for scene_id in self.G20_WAVE_1 + self.G20_WAVE_2:
            for listed in (second, first):
                e = listed[scene_id]
                self.assertEqual((e["kind"], e.get("paid"), e["needs"], e.get("category")),
                                 ("scene", True, 50, "cosy"), scene_id)
        # After wave 2 old phones see everything but Design's first four pages (§6a, Yow #56).
        self.assertEqual(set(second) - set(first), {"autumn", "spring", "cake-slice", "bus"})
        # Counted with the packs that were resting when the lists were built put back.
        away = {i for _, ids in bc.RESTING.values() for i in ids} - set(second)
        self.assertEqual(len(second) + len(away), 124)
        self.assertEqual(len(first) + len(away - bc.PAID_IDS), 120)
        self.assertEqual(set(first) - set(second), away & bc.PAID_IDS)
        self.assertIn("wedding", first)
        self.assertIn("winged-envelope", first)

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


def kinded(*specs) -> list[dict]:
    """Items from (id, kind, paid) triples, every one openable by 2.5.21."""
    return [{"id": i, "kind": k, "needs": 50, "thumb": "", **({"paid": True} if p else {})}
            for i, k, p in specs]


class OldListLeaveOut(unittest.TestCase):
    """OLD_LIST_LEAVE_OUT and its guards (general scenes plan §6a, Design #24)."""

    ITEMS = kinded(("xmas-pack", "pack", True), ("free-pack", "pack", False),
                   ("g-scene", "scene", True), ("autumn", "template", False))

    def test_wave_2_leaves_out_designs_first_four(self):
        # Design #24's order, Yow #56: four Dayleaf pages, the old list's only leave-outs.
        self.assertEqual(bc.OLD_LIST_LEAVE_OUT, ["autumn", "spring", "cake-slice", "bus"])

    def test_a_named_page_leaves_the_old_list_only(self):
        kept, out = bc.first_list(self.ITEMS, dump, leave_out=["autumn"])
        self.assertEqual([i["id"] for i in kept], ["xmas-pack", "free-pack", "g-scene"])
        self.assertEqual([i["id"] for i in out], ["autumn"])

    def test_a_paid_pack_is_never_left_out(self):
        with self.assertRaises(SystemExit) as e:
            bc.first_list(self.ITEMS, dump, leave_out=["autumn", "xmas-pack"])
        self.assertIn("paid pack xmas-pack", str(e.exception))

    def test_a_scene_or_a_free_pack_may_be_left_out(self):
        # A scene 2.5.21 does not know stays locked; a free pack is free anyway.
        kept, _ = bc.first_list(self.ITEMS, dump, leave_out=["g-scene", "free-pack"])
        self.assertEqual([i["id"] for i in kept], ["xmas-pack", "autumn"])

    def test_a_paid_pack_never_leaves_by_needs_either(self):
        # Verifier #42: needs above 71 was a second way off the old list, past the guard above.
        items = kinded(("free-pack", "pack", False), ("ny-pack", "pack", True), ("g-scene", "scene", True))
        items[1]["needs"] = 72
        with self.assertRaises(SystemExit) as e:
            bc.first_list(items, dump, leave_out=[])
        self.assertIn("ny-pack: a paid pack with needs above 71", str(e.exception))
        # A free pack or a scene may still need a newer build: it is greyed, not given away.
        items[1]["needs"] = 50
        items[0]["needs"] = items[2]["needs"] = 72
        kept, out = bc.first_list(items, dump, leave_out=[])
        self.assertEqual([i["id"] for i in kept], ["ny-pack"])
        self.assertEqual([i["id"] for i in out], ["free-pack", "g-scene"])

    def test_no_live_paid_pack_needs_more_than_71(self):
        for pack_id in bc.PAID_IDS:
            self.assertLessEqual(bc.NEEDS_BY_ID.get(pack_id, 1), bc.LAST_FIRST_LIST_BUILD, pack_id)

    def test_an_unknown_or_repeated_name_is_refused(self):
        for bad, said in ((["autum"], "autum, which is not in the list"),
                          (["autumn", "autumn"], "autumn twice")):
            with self.assertRaises(SystemExit) as e:
                bc.first_list(self.ITEMS, dump, leave_out=bad)
            self.assertIn(said, str(e.exception))

    def test_design_order_for_after_wave_2_is_all_dayleaf_pages(self):
        first_four = ["autumn", "spring", "cake-slice", "bus"]     # Design #24
        for page in first_four:
            self.assertIn(page, bc.TEMPLATE_TITLES)


class OldListTiers(unittest.TestCase):
    def test_the_floor_is_2_5_21s_forty(self):
        self.assertEqual(len(bc.FLOOR_2_5_21), 40)
        self.assertIn("christmas-market", bc.FLOOR_2_5_21)
        self.assertNotIn("reindeer-stable", bc.FLOOR_2_5_21)     # 2 Dec: list only

    def test_each_kind_gets_its_tier(self):
        self.assertEqual(bc.old_tier({"id": "christmas-market", "kind": "scene"}), (64, 40))
        self.assertEqual(bc.old_tier({"id": "say-it", "kind": "pack"}), (64, 40))
        self.assertIsNone(bc.old_tier({"id": "reindeer-stable", "kind": "scene"}))
        self.assertEqual(bc.old_tier({"id": "after-christmas", "kind": "pack"}), (bc.INLINE_MAX, 60))
        self.assertEqual(bc.old_tier({"id": "autumn", "kind": "template"}), (112, 60))

    def test_the_live_old_list_is_read_whole_by_2_5_21(self):
        live = (bc.SITE / "catalogue.json").read_text()
        ids = [i["id"] for i in json.loads(live)["items"]]
        self.assertEqual(bc.parse_2_5_21(live), ids)


def entry(i: int, **over) -> dict:
    e = {"id": f"s{i}", "kind": "scene", "title": "T", "size": "1 KB",
         "file": f"https://peel.refineco.app/scenes/s{i}.chill", "thumb": ""}
    e.update(over)
    return e


class Mirror2521(unittest.TestCase):
    """parse_2_5_21 keeps and drops what Catalogue.parse() at v2.5.21 keeps and drops."""

    def ids(self, items, v=1):
        return bc.parse_2_5_21(json.dumps({"v": v, "items": items}))

    def test_a_good_item_is_kept(self):
        self.assertEqual(self.ids([entry(0)]), ["s0"])

    def test_only_the_first_120_are_read(self):
        self.assertEqual(len(self.ids([entry(i) for i in range(125)])), 120)

    def test_bad_items_are_dropped_and_the_rest_kept(self):
        bad = [
            entry(1, thumb="A" * (64 * 1024 + 1)),                       # thumb over the cap
            {k: v for k, v in entry(2).items() if k != "title"},          # a required field missing
            entry(3, title="‮"),                                     # title cleans to nothing
            entry(4, file="https://example.com/scenes/s4.chill"),        # not Peel's host
            entry(5, file="https://peel.refineco.app/other/s5.chill"),   # not Peel's directory
            entry(6, kind="pack"),                                        # .chill claimed as a pack
            entry(7, kind="sticker"),                                     # unknown kind
            entry(8, file="https://peel.refineco.app:443/scenes/s8.chill"),  # a port
            entry(0),                                                     # a repeated id
        ]
        self.assertEqual(self.ids([entry(0)] + bad + [entry(9, thumb="A" * 64 * 1024)]), ["s0", "s9"])

    def test_a_bad_file_is_refused_whole(self):
        self.assertIsNone(self.ids([entry(0)], v=2))
        self.assertIsNone(bc.parse_2_5_21("{not json"))
        self.assertIsNone(bc.parse_2_5_21(json.dumps({"v": 1, "items": [entry(0)]})
                                          + " " * bc.MAX_BYTES))

    def test_the_build_refuses_a_list_2_5_21_would_shrink(self):
        text = json.dumps({"v": 1, "items": [entry(0), entry(1, thumb="A" * 70000)]})
        with self.assertRaises(SystemExit) as e:
            bc.read_as_2_5_21(text, ["s0", "s1"])
        self.assertIn("would drop s1", str(e.exception))
        self.assertIs(bc.read_as_2_5_21(text, ["s0"]), text)


class SecondListUntouched(unittest.TestCase):
    """Verifier #19: catalogue-2.json built with the old-list change is byte for byte the one
    built without it. Runs main() twice on a small copy of the site, tiers on and off."""

    FILES = ["packs/say-it.peel", "packs/xv7u6l0cmm/after-christmas.peel",
             "scenes/lantern-alley.chill", "scenes/reindeer-stable.chill",
             "dayleaf/autumn.webp", "dayleaf/night-market.webp"]

    def build(self, root: pathlib.Path, tiers: bool) -> tuple[bytes, bytes]:
        import contextlib, io, shutil
        site, assets = root / "site", root / "assets"
        for rel in self.FILES:
            (site / rel).parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(bc.SITE / rel, site / rel)
        shutil.copytree(bc.SITE / "dayleaf" / "fx", site / "dayleaf" / "fx")
        names = ("SITE", "PACKS_DIR", "SCENES_DIR", "TEMPLATES_DIR", "TEMPLATE_FX_DIR", "ASSETS",
                 "THUMBS", "PREVIEWS", "SITE_PREVIEWS", "OLD_LIST_TIERS", "OLD_LIST_LEAVE_OUT")
        saved = {n: getattr(bc, n) for n in names}
        try:
            bc.SITE, bc.PACKS_DIR, bc.SCENES_DIR = site, site / "packs", site / "scenes"
            bc.TEMPLATES_DIR, bc.TEMPLATE_FX_DIR = site / "dayleaf", site / "dayleaf" / "fx"
            bc.ASSETS, bc.THUMBS, bc.PREVIEWS = assets, assets / "catalogue", assets / "previews"
            bc.SITE_PREVIEWS, bc.OLD_LIST_TIERS = site / "packs" / "img", tiers
            bc.OLD_LIST_LEAVE_OUT = []      # the small copy holds none of the live list's names
            with contextlib.redirect_stdout(io.StringIO()):
                bc.main()
        finally:
            for n, v in saved.items():
                setattr(bc, n, v)
        return (site / "catalogue-2.json").read_bytes(), (site / "catalogue.json").read_bytes()

    def test_catalogue_2_is_byte_identical_with_and_without_tiers(self):
        import tempfile
        with tempfile.TemporaryDirectory() as a, tempfile.TemporaryDirectory() as b:
            second_on, first_on = self.build(pathlib.Path(a), tiers=True)
            second_off, first_off = self.build(pathlib.Path(b), tiers=False)
        self.assertEqual(second_on, second_off)
        # And the switch did something, so the equality above is not two untiered builds.
        self.assertNotEqual(first_on, first_off)
        self.assertLess(len(first_on), len(first_off))


class SceneRail(unittest.TestCase):
    """The scenes.html rail draws scene pictures at INLINE_MAX, not catalogue-2.json's 420 px
    (general scenes, wave 1: 559 KB page instead of 979 KB). The 22 cards live before wave 1 stay
    byte for byte as they were (sha256 of each card, read from scenes.html at 8749b5d)."""

    LIVE_CARDS = {
        "christmas-eve": "46dff2305f145ae1bd2fb3cfe4c07b93c5f29f2dbaca5ec9dfb080f6be549209",
        "christmas-morning": "392b00cfbdc7d4da806c8619dd872a77366e4a2278bcdc09aea364bc091fd47e",
        "snowy-lighthouse": "6ff8a941b11e7243bf54670d0979ad3c12273b9e9ffc0d5247de2b6561598afd",
        "cocoa-cafe": "5c4f9dd3fe6a274cc24b8b86a41f58f8357dd00281ab1bce23f4ee8dd0434843",
        "beach-christmas": "79968528ea2fc33396529378e1e73cf262a029bebe117c569585add7c0e29c9e",
        "toy-shop-after-hours": "8a19dbb4c10e1831b78fd48cb4296f67353193de7b3e731db93916978d896b99",
        "sledding-hill": "895ec9b4e48d46b4ae7acdf68ed23677f5d83580b53b02808e79d73ccec92103",
        "reindeer-stable": "504bb00cf153517eb754bc30f9ab0988a86c1bba5c31e7869ce04a51f5364533",
        "tree-farm-at-dusk": "8c3a53a857596189d123875ba86afcfec80f1df464dd8d777481f5a6eb1c846f",
        "north-pole-post-office": "ebf2b9db3271fa312e2519310e2cd750fd24b5462e3e5c2bcbab0ca831a18ef6",
        "christmas-market": "5f84ff712f3984be4aca12f593d0c9c622acd3b23dcc38718c52044bd40730bb",
        "aurora-cabin": "54a81a483287d9dfc133f02a3135c720e16bdcd9331c73db50878474773508d0",
        "santas-workshop": "da4deb9681e0dc3d5d8b3357a8d56edefcc2672f3f4ea0e9620232f19577a7a1",
        "last-tram-home": "a7ee01b5e8c778a458427f60350fce978821e1ed040031e42f3906d60dec5cc1",
        "gingerbread-kitchen": "4eb946d0a703c8809e326944a9b08b160d7d0e0689dda5da0d2cb83f2bc6a11d",
        "rooftop-sleigh": "9d58e09bb192216be5ef549952a68cf38fce75936b03e1045ca82f1441607a7c",
        "village-night": "22d2ca10cd943b5ca5d4742f053d2335f8a2b2fd0a11391a163d29c4f6b11394",
        "lantern-alley": "81c4e6b83b5f2b4909b7a6f29c53eca404826de34e173c7e2af0017883354f2f",
        "firefly-jar": "2efff6a49e787edb5d8de23e6dd4e154aa1adbcd4b43427cf8c6674a3a845a9d",
        "knock-twice": "60021d4c114ae8f4f136fb5bd31558314e5bfb491e60e99f499238a6caaf1faa",
        "first-lamp": "8890183f45a189f82f50b99978144b8568b582203dd251213c75e1170b01c288",
        "deepavali-doorstep": "27aca9f670386ef6cfba0d7980dea0f4d89ff807ba5f92cfa2511db42bd21ec3",
    }

    @staticmethod
    def rail_cards() -> dict:
        import re
        html = (bc.SITE / "scenes.html").read_text()
        rail = re.search(r"<!-- scenedeck:start -->.*?<!-- scenedeck:end -->", html, re.S).group(0)
        return {m.group(2): m.group(1) for m in re.finditer(
            r'(<button class="pcard[^"]*" [^>]*id="tab-([a-z0-9-]+)".*?</button>)', rail, re.S)}

    def test_the_live_cards_are_unchanged(self):
        import hashlib
        cards = self.rail_cards()
        for slug, digest in self.LIVE_CARDS.items():
            self.assertEqual(hashlib.sha256(cards[slug].encode()).hexdigest(), digest, slug)

    def test_rail_pictures_are_inline_max(self):
        import base64, io, re
        from PIL import Image
        cards = self.rail_cards()
        self.assertEqual(len(cards), 42)
        for slug, card in cards.items():
            for b64 in re.findall(r"data:image/webp;base64,([A-Za-z0-9+/=]+)", card):
                side = max(Image.open(io.BytesIO(base64.b64decode(b64))).size)
                self.assertLessEqual(side, bc.INLINE_MAX, slug)


class Resting(unittest.TestCase):
    DAY = datetime.date(2026, 12, 26)

    def items(self):
        return ([{"id": i, "kind": "pack", "paid": i in bc.PAID_IDS,
                  "manifestSha256": bc.PAID_IN_EVERY_BUILD_FROM_72.get(i, "other")} for run in bc.RUNS.values()
                 for i in run if i in bc.resting(self.DAY) | {"say-it", "gleany-naughty", "moth-lights"}]
                + [{"id": "christmas-eve", "kind": "scene"}])

    def test_28_packs_rest_and_the_ones_kept_do_not(self):
        rest = bc.resting(self.DAY)
        self.assertEqual(len(rest), 28)
        self.assertEqual(sum(len(ids) for _, ids in bc.RESTING.values()), 28)
        for kept in ("sweater-weather", "snowman-friends", "cocoa-and-cookies", "after-christmas",
                     "half-of-this", "moth-lights", "dead-honest", "sir-crow"):
            self.assertNotIn(kept, rest)

    def test_each_season_comes_back_on_its_day_and_not_before(self):
        for name, (back, ids) in bc.RESTING.items():
            self.assertTrue(set(ids) <= bc.resting(back - datetime.timedelta(days=1)), name)
            self.assertFalse(set(ids) & bc.resting(back), name)
            lead, _ = bc.OCCASION_WINDOW[name]
            day, known = bc._occasion_day(name, back.year)
            self.assertTrue(known)
            self.assertEqual((day - back).days, lead, name)
        self.assertEqual(bc.resting(datetime.date(2027, 10, 31)), set())

    def test_the_new_list_loses_them_all_and_the_old_list_keeps_the_paid(self):
        rest, items = bc.resting(self.DAY), self.items()
        new = {i["id"] for i in bc.put_away(items, rest, old_list=False)}
        old = {i["id"] for i in bc.put_away(items, rest, old_list=True)}
        self.assertEqual(new, {"say-it", "gleany-naughty", "moth-lights", "christmas-eve"})
        self.assertEqual(old - new, {i for i in rest if i in bc.PAID_IDS})
        self.assertEqual(rest - old, {"merry-bright", "happy-deepavali", "little-diya", "kolam-lights",
                                      "low-light", "ghost-says", "halloween", "halloween-night"})

    def test_a_paid_pack_the_app_does_not_know_cannot_rest(self):
        with self.assertRaises(SystemExit) as e:
            bc.put_away(self.items(), {"gleany-naughty"}, old_list=False)
        self.assertIn("import free", str(e.exception))

    def test_a_paid_pack_rebuilt_since_cannot_rest(self):
        items = [dict(i, manifestSha256="rebuilt") if i["id"] == "mayil" else i for i in self.items()]
        with self.assertRaises(SystemExit) as e:
            bc.put_away(items, bc.resting(self.DAY), old_list=False)
        self.assertIn("mayil", str(e.exception))

    def test_a_wrong_name_or_a_scene_cannot_rest(self):
        for bad in ("no-such-pack", "christmas-eve"):
            with self.assertRaises(SystemExit):
                bc.put_away(self.items(), {bad}, old_list=False)


if __name__ == "__main__":
    unittest.main()
