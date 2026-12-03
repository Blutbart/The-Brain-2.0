"""Stufe 8b (3): Wissenszuwachs. Alle Tage und Zeiten fest, nie die echte Uhr."""
import os
import tempfile
import unittest
from datetime import date, datetime
from pathlib import Path

from tests.helpers import make_vault
from tests.test_store import fts5_available
from thebrain import api, config, growth
from thebrain.indexer import run_index

D1, D2 = date(2026, 6, 14), date(2026, 6, 15)


class UpdateTests(unittest.TestCase):
    def test_baseline_then_new(self):
        with tempfile.TemporaryDirectory() as t:
            g = growth.update(t, "v", [("a", 10), ("b", 5)], 1, D1)
            self.assertEqual(g["first_seen"], {"a": "", "b": ""})  # erster Lauf = Ausgangsstand
            self.assertEqual(g["baseline"], "2026-06-14")
            g = growth.update(t, "v", [("a", 12), ("c", 3)], 2, D2)
            self.assertEqual(g["first_seen"], {"a": "", "c": "2026-06-15"})  # b fällt weg
            self.assertEqual(g["days"]["2026-06-15"], {"notes": 2, "words": 15, "links": 2, "n0": 2, "w0": 15})
            self.assertEqual(g["days"]["2026-06-14"]["words"], 15)
            g = growth.update(t, "v", [("a", 12), ("c", 3), ("d", 7)], 2, D2)  # zweiter Lauf am selben Tag
            self.assertEqual(g["first_seen"]["c"], "2026-06-15")
            self.assertEqual((g["days"]["2026-06-15"]["n0"], g["days"]["2026-06-15"]["w0"]), (2, 15))  # bleibt

    def test_delta_within_first_day(self):
        with tempfile.TemporaryDirectory() as t:
            growth.update(t, "v", [("a", 10)], 0, D2)
            g = growth.update(t, "v", [("a", 10), ("b", 5)], 0, D2)
            self.assertEqual(g["days"]["2026-06-15"], {"notes": 2, "words": 15, "links": 0, "n0": 1, "w0": 10})

    def test_old_days_dropped_and_bad_file(self):
        with tempfile.TemporaryDirectory() as t:
            growth.update(t, "v", [("a", 1)], 0, date(2025, 1, 1))
            g = growth.update(t, "v", [("a", 1)], 0, D2)
            self.assertEqual(list(g["days"]), ["2026-06-15"])
            (Path(t) / "vaults/v/growth.json").write_text("kaputt")
            self.assertEqual(growth.load(t, "v"), {})


@unittest.skipUnless(fts5_available(), "SQLite ohne FTS5")
class ViewTests(unittest.TestCase):
    def test_view_counts(self):
        with tempfile.TemporaryDirectory() as t:
            home = Path(t) / "home"
            root = make_vault(Path(t) / "v", {"alt.md": "# Alt\neins zwei", "geaendert.md": "# G\nText"})
            vid = config.add_vault(home, root).id
            old = datetime(2026, 6, 14, 12, 0).timestamp()
            for f in ("alt.md", "geaendert.md"):
                os.utime(root / f, (old, old))
            run_index(home, vid, today=D1)
            (root / "neu.md").write_text("# Neu\ndrei vier fünf", encoding="utf-8")
            t9, t14 = datetime(2026, 6, 15, 9, 5).timestamp(), datetime(2026, 6, 15, 14, 0).timestamp()
            os.utime(root / "neu.md", (t9, t9))
            os.utime(root / "geaendert.md", (t14, t14))
            run_index(home, vid, today=D2)
            v = api.growth_view(home, vid, today=D2)
            self.assertEqual([n["id"] for n in v["new"]], ["neu"])
            self.assertEqual([n["id"] for n in v["changed"]], ["geaendert"])
            self.assertEqual((v["new_count"], v["changed_count"], v["notes_delta"]), (1, 1, 1))
            self.assertEqual(v["hours"][9], 1)
            self.assertEqual(v["hours"][14], 1)
            self.assertEqual(sum(v["hours"]), 2)
            self.assertGreater(v["words_delta"], 0)
            self.assertEqual(len(v["days"]), 14)
            self.assertEqual(v["days"][-1], {"date": "2026-06-15", "notes": 3, "words": v["days"][-1]["words"], "new": 1})
            self.assertEqual(v["days"][-2]["new"], 0)
            self.assertIsNone(v["days"][0]["notes"])
            self.assertTrue(v["tracked"])

    def test_view_without_data(self):
        with tempfile.TemporaryDirectory() as t:
            home = Path(t) / "home"
            root = make_vault(Path(t) / "v", {"a.md": "# A"})
            vid = config.add_vault(home, root).id
            v = api.growth_view(home, vid, today=D2)
            self.assertFalse(v["tracked"])
            self.assertEqual(v["new"], [])


if __name__ == "__main__":
    unittest.main()
