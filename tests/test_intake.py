"""Stufe 8b (9): Aufnahmeregel aus CLAUDE.md/AGENTS.md finden, beim Einarbeiten mitgeben, Einschätzung der KI."""
import tempfile
import unittest
from datetime import datetime
from pathlib import Path

from tests.helpers import make_vault
from thebrain import api, config, entry

FIXED = lambda: datetime(2026, 3, 1, 9, 0)  # noqa: E731

RULES = """# Regeln

## Was ins Brain gehört

Nur Wissen über mich, Geräte, Verträge.
Nicht: Rezepte, Nachrichten.

### Beispiel
Kauf mit Begründung.

## Die Regeln
1. Kurz antworten.
"""


class IntakeSectionTests(unittest.TestCase):
    def test_finds_section_until_same_level(self):
        found = entry.intake_section([("brain/AGENTS.md", RULES)], "was ins brain")
        self.assertEqual(found["path"], "brain/AGENTS.md")
        self.assertEqual(found["heading"], "Was ins Brain gehört")
        self.assertIn("Nicht: Rezepte", found["text"])
        self.assertIn("### Beispiel", found["text"])     # Unterabschnitt gehört dazu
        self.assertNotIn("Kurz antworten", found["text"])

    def test_off_missing_and_code(self):
        self.assertIsNone(entry.intake_section([("a", RULES)], ""))
        self.assertIsNone(entry.intake_section([("a", "# Nichts davon\nText")], "Was ins Brain"))
        code = "```\n## Was ins Brain gehört\nfalsch\n```\n"
        self.assertIsNone(entry.intake_section([("a", code)], "Was ins Brain"))
        empty = "## Was ins Brain gehört\n\n## Weiter\nx\n"
        self.assertIsNone(entry.intake_section([("a", empty)], "Was ins Brain"))
        # erste Fundstelle in Reihenfolge der Regel-Dateien
        two = [("CLAUDE.md", "## Was ins Brain gehört\nA"), ("AGENTS.md", "## Was ins Brain gehört\nB")]
        self.assertEqual(entry.intake_section(two, "Was ins Brain")["text"], "A")

    def test_request_contains_rule(self):
        intake = {"path": "AGENTS.md", "heading": "Was ins Brain gehört", "text": "Nur Eigenes."}
        req = entry.build_request("# N\n", "Eintrag", [], intake)
        self.assertIn("## Aufnahmeregel (aus AGENTS.md", req)
        self.assertIn("Nur Eigenes.", req)
        self.assertNotIn("Aufnahmeregel", entry.build_request("# N\n", "Eintrag", []))


class IntakeApiTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        t = Path(self.tmp.name)
        self.home = t / "home"
        self.root = make_vault(t / "v", {"brain/AGENTS.md": RULES, "brain/wiki/geraete.md": "# Geräte\n- Router\n",
                                         "Posteingang/x.md": "# X\n", "anders/n.md": "# N\nZeile\n"})
        self.vid = config.add_vault(self.home, self.root).id
        api.reindex(self.home, self.vid, force=True)

    def test_intake_view_note_folder_off(self):
        r = api.intake_view(self.home, self.vid, "brain/wiki/geraete")
        self.assertEqual(r["path"], "brain/AGENTS.md")
        self.assertTrue(api.intake_view(self.home, self.vid, "anders/n")["missing"])
        self.assertEqual(api.intake_view(self.home, self.vid, folder="brain/wiki")["path"], "brain/AGENTS.md")
        self.assertTrue(api.intake_view(self.home, self.vid)["missing"])  # Posteingang hat keine Regel
        with self.assertRaises(api.ApiError):
            api.intake_view(self.home, self.vid, folder="../x")
        config.update_vault(self.home, self.vid, stage8b={"intake_heading": ""})
        self.assertTrue(api.intake_view(self.home, self.vid, "brain/wiki/geraete")["off"])

    def test_propose_passes_rule_and_returns_verdict(self):
        seen = {}

        def ask(prompt, schema, system, cwd):
            seen.update(prompt=prompt, schema=schema, system=system)
            return {"einfuegungen": [{"nach_zeile": 2, "text": "- Rezept Kuchen"}], "hinweis": "unter Liste",
                    "aufnahme": {"passt": False, "grund": "Rezepte gehören nicht ins Brain."}}
        v = config.get_vault(self.home, self.vid)
        res = entry.propose(self.home, self.vid, self.root, "brain/wiki/geraete.md", "Rezept Kuchen", False, ask,
                            FIXED, v.intake_heading)
        self.assertIn("Aufnahmeregel", seen["prompt"])
        self.assertIn("aufnahme", seen["schema"]["properties"])
        self.assertIn("Aufnahmeregel", seen["system"])
        self.assertEqual(res["aufnahme"], {"passt": False, "grund": "Rezepte gehören nicht ins Brain.",
                                           "path": "brain/AGENTS.md"})
        # ohne Regel: keine Einschätzung, auch wenn die KI eine liefert
        res2 = entry.propose(self.home, self.vid, self.root, "anders/n.md", "x", False, ask, FIXED, v.intake_heading)
        self.assertNotIn("aufnahme", res2)
        self.assertNotIn("Aufnahmeregel", seen["prompt"])


if __name__ == "__main__":
    unittest.main()
