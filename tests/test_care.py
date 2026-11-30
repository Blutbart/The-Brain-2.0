import tempfile
import unicodedata
import unittest
from datetime import date
from pathlib import Path

from tests.helpers import make_vault
from tests.test_store import fts5_available
from thebrain import care
from thebrain.config import add_vault, get_vault, update_vault, vault_data_dir
from thebrain.indexer import run_index
from thebrain.note import parse_note
from thebrain.store import build_store, list_notes

TODAY = date(2026, 6, 15)  # fest, nie die echte Uhr


def N(path, text):
    return parse_note(path, text.encode("utf-8"), ["titel"], ["tags"])


@unittest.skipUnless(fts5_available(), "SQLite ohne FTS5")
class CareTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.db = Path(self.tmp.name) / "index.sqlite"

    def build(self, notes):
        build_store(self.db, notes, {n.id: "" for n in notes})

    def test_duplicates_casefold_nfc(self):
        nfd = unicodedata.normalize("NFD", "Über Größe")
        self.build([N("a.md", "# Über Größe\nText genug hier drin"),
                    N("x/b.md", f"# {nfd}\nanderer Text"),
                    N("c.md", "# über größe\nnoch einer"),
                    N("d.md", "# Allein\nnur einmal")])
        res = care.duplicates(self.db)
        self.assertEqual(res["count"], 1)
        group = res["items"][0]
        self.assertEqual([n["id"] for n in group["notes"]], ["a", "c", "x/b"])

    def test_missing_fields_off_when_empty(self):
        self.build([N("a.md", "# A\nText")])
        self.assertEqual(care.missing_fields(self.db, []), {"count": 0, "items": [], "off": True})
        self.assertTrue(care.missing_fields(self.db, ["  "])["off"])
        self.build([N("a.md", "---\nstatus: aktiv\ntyp:\n---\n# A"),
                    N("b.md", "---\nStatus: x\ntyp: notiz\n---\n# B")])
        res = care.missing_fields(self.db, ["status", "Typ"])
        self.assertFalse(res["off"])
        self.assertEqual(res["items"], [{"id": "a", "title": "A", "missing": ["typ"]}])

    def test_stale_with_fixed_today(self):
        self.build([N("alt.md", "---\naktualisiert: 2025-06-14\n---\n# Alt"),
                    N("grenze.md", "---\naktualisiert: 2025-06-15\n---\n# Grenze"),
                    N("neu.md", "---\naktualisiert: 2026-01-01T10:00\n---\n# Neu"),
                    N("uralt.md", "---\naktualisiert: 2020-02-29\n---\n# Uralt")])
        res = care.stale(self.db, "aktualisiert", 12, TODAY)
        self.assertEqual([n["id"] for n in res["items"]], ["uralt", "alt"])
        self.assertEqual(res["items"][1]["months"], 12)
        self.assertEqual(res["items"][0]["date"], "2020-02-29")
        self.assertEqual(care.months_before(date(2026, 3, 31), 1), date(2026, 2, 28))

    def test_stale_ignores_missing_field(self):
        self.build([N("a.md", "# Ohne Feld"),
                    N("b.md", "---\naktualisiert: irgendwann\n---\n# Kein Datum"),
                    N("c.md", "---\naktualisiert: 2019-13-40\n---\n# Falsch")])
        self.assertEqual(care.stale(self.db, "aktualisiert", 12, TODAY)["count"], 0)
        self.assertEqual(care.stale(self.db, "", 12, TODAY)["count"], 0)

    def test_conflict_sections_any_level(self):
        self.build([N("a.md", "# A\n## Offene Widersprüche\n- Preis 10 oder 12?\n- Datum unklar\n"
                              "### Widerspruch Detail\n- innen\n## Ende\ntext"),
                    N("b.md", "# B\n#### widersprüchlich\nZwei Quellen sagen anderes.\n"),
                    N("c.md", "# C\n## Sonstiges\nWidersprüche im Text zählen nicht\n")])
        res = care.conflicts(self.db, "Widerspr")
        self.assertEqual(res["count"], 2)
        a, b = res["items"]
        self.assertEqual((a["id"], a["heading"], a["level"]), ("a", "Offene Widersprüche", 2))
        self.assertEqual(a["items"][:2], ["Preis 10 oder 12?", "Datum unklar"])
        self.assertEqual((b["id"], b["level"]), ("b", 4))
        self.assertEqual(b["items"], ["Zwei Quellen sagen anderes."])

    def test_conflict_section_none_marker_ignored(self):
        self.build([N("a.md", "# A\n## Widersprüche\n_Keine._\n"),
                    N("b.md", "# B\n## Widersprüche\n- keine\n"),
                    N("c.md", "# C\n## Widersprüche\n\n## Weiter\nx"),
                    N("d.md", "# D\n## Widersprüche\n–\n")])
        self.assertEqual(care.conflicts(self.db, "Widerspr")["count"], 0)
        self.assertEqual(care.conflicts(self.db, "")["count"], 0)

    def test_empty_counts_body_without_header(self):
        self.build([N("a.md", "---\ntitel: A\nlang: sehr langer Kopf mit vielen Zeichen\n---\nkurz"),
                    N("b.md", "Hier steht genug Text für eine richtige Notiz.")])
        self.assertEqual([n["id"] for n in care.empty(self.db)["items"]], ["a"])

    def test_lists_limited(self):
        self.build([N(f"n{i:03d}.md", "# Gleich\nx") for i in range(care.LIST_MAX + 5)])
        res = care.empty(self.db)
        self.assertEqual(res["count"], care.LIST_MAX + 5)
        self.assertEqual(len(res["items"]), care.LIST_MAX)


@unittest.skipUnless(fts5_available(), "SQLite ohne FTS5")
class CommentDirTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        base = Path(self.tmp.name)
        self.home = base / "home"
        root = make_vault(base / "Tresor", {
            "Haus.md": "# Haus\nText",
            "Kommentare/Haus.md": "---\ntyp: kommentare\nnotiz: Haus.md\n---\n## Kommentar",
            "Notizen/Kommentare/x.md": "# Tiefer\nnur oben ausgeschlossen",
        })
        self.vault = add_vault(self.home, root)

    def test_comment_dir_excluded_from_index(self):
        run_index(self.home, self.vault.id)
        db = vault_data_dir(self.home, self.vault.id) / "index.sqlite"
        ids = [n["id"] for n in list_notes(db)]
        self.assertIn("Haus", ids)
        self.assertIn("Notizen/Kommentare/x", ids)
        self.assertNotIn("Kommentare/Haus", ids)
        update_vault(self.home, self.vault.id, comment_dir="Rückmeldungen")
        self.assertEqual(get_vault(self.home, self.vault.id).comment_dir, "Rückmeldungen")
        run_index(self.home, self.vault.id)
        self.assertIn("Kommentare/Haus", [n["id"] for n in list_notes(db)])


if __name__ == "__main__":
    unittest.main()
