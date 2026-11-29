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


if __name__ == "__main__":
    unittest.main()
