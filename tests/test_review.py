import tempfile
import unittest
from datetime import date, datetime
from pathlib import Path

from tests.helpers import make_vault
from tests.test_store import fts5_available
from thebrain import api, backup, review, vaultwrite


@unittest.skipUnless(fts5_available(), "SQLite ohne FTS5")
class ReviewTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        base = Path(self.tmp.name)
        self.home = base / "home"
        self.root = make_vault(base / "T", {
            "alt.md": "---\nwiedervorlage: 2030-03-01\n---\n# Alt",
            "heute.md": "---\nwiedervorlage: 2030-03-10\n---\n# Heute",
            "bald.md": "---\nwiedervorlage: 2030-03-24\n---\n# Bald",
            "spaeter.md": "---\nwiedervorlage: 2030-03-25\n---\n# Später",
            "ohne.md": "# Ohne",
        })
        self.vid = api.add_vault(self.home, str(self.root), catalog=False)["id"]
        self.db = Path(self.home) / "vaults" / self.vid / "index.sqlite"

    def test_review_groups_with_fixed_today(self):
        d = review.due(self.db, date(2030, 3, 10))
        self.assertEqual([n["id"] for n in d["overdue"]], ["alt"])
        self.assertEqual([n["id"] for n in d["today"]], ["heute"])
        self.assertEqual([n["id"] for n in d["soon"]], ["bald"])  # 14 Tage, „später“ ist der 15.
        self.assertEqual(d["count"], 2)
        self.assertEqual(d["soon"][0]["review"], "2030-03-24")
        self.assertEqual(d["soon"][0]["title"], "Bald")
        self.assertEqual([n["id"] for n in d["later"]], ["spaeter"])  # alle übrigen, damit nichts verschwindet

    def test_review_relative_dates_month_end(self):
        t = date(2030, 1, 31)
        self.assertEqual(review.resolve("morgen", t), "2030-02-01")
        self.assertEqual(review.resolve("woche", t), "2030-02-07")
        self.assertEqual(review.resolve("monat", t), "2030-02-28")
        self.assertEqual(review.resolve("monat", date(2032, 1, 31)), "2032-02-29")
        self.assertEqual(review.resolve("monat", date(2030, 12, 15)), "2031-01-15")
        self.assertEqual(review.resolve("2031-05-06", t), "2031-05-06")
        self.assertIsNone(review.resolve("entfernen", t))
        for bad in ("übermorgen", "2031-02-30", "", None, 5):
            with self.assertRaises(ValueError):
                review.resolve(bad, t)

    def test_review_set_backs_up_first(self):
        fp = vaultwrite.fingerprint(self.root / "ohne.md")
        clock = lambda: datetime(2030, 3, 10, 9, 0, 0)
        res = review.set_review(self.home, self.vid, self.root, "ohne.md", "wiedervorlage", "morgen", fp, clock)
        self.assertEqual(res["review"], "2030-03-11")
        self.assertEqual((self.root / "ohne.md").read_text(), "---\nwiedervorlage: 2030-03-11\n---\n# Ohne")
        bs = backup.list_backups(self.home, self.vid)
        self.assertEqual(len(bs), 1)
        self.assertTrue(bs[0]["single"])
        saved = backup.backup_dir(self.home, self.vid, bs[0]["id"]) / "dateien" / "ohne.md"
        self.assertEqual(saved.read_text(), "# Ohne")
        # erledigt: Zeile weg, Kopf bleibt
        res = review.set_review(self.home, self.vid, self.root, "ohne.md", "wiedervorlage", "entfernen",
                                res["fp"], clock)
        self.assertEqual(res["review"], "")
        self.assertEqual((self.root / "ohne.md").read_text(), "---\n---\n# Ohne")

    def test_review_api(self):
        n = api.note_view(self.home, self.vid, "ohne")
        self.assertIn("fp", n)
        self.assertEqual(n["review"], "")
        res = api.review_set(self.home, self.vid, "ohne", {"when": "2030-04-01", "fp": n["fp"]},
                             clock=lambda: datetime(2030, 3, 10))
        self.assertEqual(res["review"], "2030-04-01")
        with self.assertRaises(api.ApiError) as cm:
            api.review_set(self.home, self.vid, "ohne", {"when": "morgen", "fp": n["fp"]})
        self.assertEqual(cm.exception.status, 409)
        with self.assertRaises(api.ApiError) as cm:
            api.review_set(self.home, self.vid, "ohne", {"when": "morgen"})
        self.assertEqual(cm.exception.status, 400)
        v = api.review_view(self.home, self.vid, today=date(2030, 3, 10))
        self.assertEqual(v["count"], 2)
