"""Stufe 8a: Einrichtungs-Prompt für Claude Code (lokal gesammelt, ohne Notiztexte, Anlegen erst nach Zustimmung)."""
import inspect
import json
import re
import subprocess
import tempfile
import unittest
from datetime import date
from pathlib import Path

from thebrain import api, config, prompt, setup_prompt
from tests.helpers import make_vault

SECRET = "Geheimsatz-Zebra-4711"


class SetupPromptBase(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        base = Path(self.tmp.name)
        self.home = base / "home"
        files = {
            "Eingang/Idee.md": f"---\ntags: [idee, garten]\n---\n# Idee\n\n{SECRET}\n",
            "Wissen/Technik/Netz.md": f"# Netz\n\n#technik {SECRET}\n",
            "Wissen/Technik/Tief/Tiefer/Ganz tief.md": "# Ganz tief\n",
            "Muster/Projekt.md": "# Vorlage Projekt\n",
            "Leer.md": "",
            "CLAUDE.md": "# Regeln\n\nSchreibe kurz.\n",
            "Wissen/AGENTS.md": "# Regeln Wissen\n",
            ".claude/skills/pflege/SKILL.md": "geheim-im-skill",
        }
        self.root = make_vault(base / "Tresor", files)
        v = config.add_vault(self.home, self.root)
        self.vid = v.id
        config.update_vault(self.home, self.vid, inbox_dir="Eingang", template_dir="Muster", project_dir="Vorhaben",
                            plan_dir="Planung")
        api.reindex(self.home, self.vid, force=True)

    def tearDown(self):
        self.tmp.cleanup()

    def vault(self):
        return config.get_vault(self.home, self.vid)

    def collect(self, mode="first"):
        return setup_prompt.collect(self.root, self.vault(), api._db(self.home, self.vid), mode,
                                    api._graph(self.home, self.vid), today=date(2026, 1, 15))  # feste Uhr


class CollectTests(SetupPromptBase):
    def test_excluded_folders_not_in_prompt(self):
        # Review: ausgeschlossene Ordner (evtl. privat) dürfen weder als Name noch mit Regeldatei auftauchen
        make_vault(self.root, {"Privat-Geheimordner/CLAUDE.md": "# privat\n", "Privat-Geheimordner/x.md": "# x\n"})
        config.update_vault(self.home, self.vid, exclude=list(self.vault().exclude) + ["/Privat-Geheimordner/"])
        api.reindex(self.home, self.vid, force=True)
        for mode in setup_prompt.MODES:
            p = setup_prompt.build(self.collect(mode), mode)["prompt"]
            self.assertNotIn("Privat-Geheimordner", p)

    def test_collect_no_note_text(self):
        for mode in setup_prompt.MODES:
            res = setup_prompt.build(self.collect(mode), mode)
            self.assertNotIn(SECRET, res["prompt"])
            self.assertNotIn("geheim-im-skill", res["prompt"])  # aus .claude/ nur Namen
            self.assertIn(".claude/skills/pflege/SKILL.md", res["prompt"])

    def test_collect_tree_depth_and_limit(self):
        c = self.collect()
        names = [f for f, _ in c["folders"]]
        self.assertIn("Wissen/Technik/Tief", names)
        self.assertNotIn("Wissen/Technik/Tief/Tiefer", names)  # nur bis Tiefe 3
        self.assertEqual(dict(c["folders"])["Wissen"], 3)  # samt Unterordnern (Netz, Ganz tief, AGENTS.md)
        self.assertNotIn(".claude", names)
        make_vault(self.root, {f"Viele/O{i:03d}/n.md": "x" for i in range(200)})
        c = self.collect()
        self.assertEqual(len(c["folders"]), setup_prompt.MAX_FOLDERS)
        self.assertGreater(c["folders_total"], setup_prompt.MAX_FOLDERS)
        self.assertIn("Nur die ersten 150", setup_prompt.build(c, "first")["prompt"])

    def test_collect_finds_claude_md_agents_md(self):
        c = self.collect()
        self.assertEqual(c["rule_files"], ["CLAUDE.md", "Wissen/AGENTS.md"])
        self.assertEqual(c["templates"], ["Projekt.md"])
        self.assertEqual(c["rules_text"], [])  # Erst-Einrichtung: kein Text der Anweisungen
        self.assertEqual(dict(c["tags"])["idee"], 1)

    def test_followup_includes_rules_text_limited(self):
        c = self.collect("followup")
        self.assertEqual([r for r, _ in c["rules_text"]], ["CLAUDE.md", "Wissen/AGENTS.md"])
        p = setup_prompt.build(c, "followup")["prompt"]
        self.assertIn("Schreibe kurz.", p)
        (self.root / "CLAUDE.md").write_text("x" * 50_000, encoding="utf-8")
        c = self.collect("followup")
        self.assertEqual(sum(len(t) for _, t in c["rules_text"]), setup_prompt.RULES_MAX)
        self.assertTrue(c["rules_cut"])
        self.assertIn("Gekürzt", setup_prompt.build(c, "followup")["prompt"])


class BuildTests(SetupPromptBase):
    def test_build_has_confirm_rule(self):
        for mode in setup_prompt.MODES:
            p = setup_prompt.build(self.collect(mode), mode, "Ich will Rezepte sammeln.")["prompt"]
            self.assertIn("Lege nichts an und ändere nichts, bevor ich den einzelnen Punkt bestätigt habe", p)
            self.assertIn("Lösche nichts und verschiebe nichts", p)
            self.assertIn("Keine Zugangsdaten", p)
            for group in ("A. Anweisungen", "B. Ordner und Vorlagen", "C. Eigene Arbeitsordner und Skills", "D. Einstellungen"):
                self.assertIn(group, p)
            self.assertIn("Ich will Rezepte sammeln.", p)

    def test_build_uses_vault_folder_settings(self):
        p = setup_prompt.build(self.collect(), "first")["prompt"]
        self.assertIn("Posteingang (Schnellerfassung): Eingang", p)
        self.assertIn("Vorlagen: Muster", p)
        self.assertIn("Projekte: Vorhaben", p)
        self.assertIn("Vorplanung: Planung", p)

    def test_no_fixed_folder_names(self):
        src = inspect.getsource(setup_prompt)
        for fixed in ("00 Posteingang", "10 Projekte", "AI_OS", "Second Brain", "90 Archiv", "05 Vorplanung"):
            self.assertNotIn(fixed, src)
        p = setup_prompt.build(self.collect(), "first")["prompt"]
        self.assertNotRegex(p, r"\b\d\d [A-ZÄÖÜ]\w+/")  # keine nummerierten Standardordner

    def test_prompt_size_limited(self):
        make_vault(self.root, {f"Sehr langer Ordnername Nummer {i:04d} mit viel Text/n.md": "x" for i in range(140)})
        c = self.collect("followup")
        c["folders"] = c["folders"] * 20  # künstlich riesig
        res = setup_prompt.build(c, "followup", "y" * 10_000)
        self.assertLessEqual(res["chars"], setup_prompt.PROMPT_LIMIT)
        self.assertTrue(res["cut"])
        self.assertIn("Gekürzt", res["prompt"])
        self.assertIn("Lege nichts an", res["prompt"])  # der Auftrag bleibt immer drin


class ApiSetupPromptTests(SetupPromptBase):
    def test_handoff_with_fake_runner(self):
        calls = []
        r = api.setup_prompt_preview(self.home, self.vid, {"mode": "first", "intent": ""})
        self.assertFalse(r["has_last"])
        res = api.setup_prompt_handoff(self.home, self.vid, {"prompt": r["prompt"], "mode": "first", "skip_backup": True},
                                       runner=calls.append)
        self.assertEqual(res["mode"], "terminal")
        self.assertEqual(calls[0][:3], ["/usr/bin/open", "-a", "Terminal"])
        cf = Path(calls[0][3])
        self.assertEqual(cf.with_suffix(".md").read_text(encoding="utf-8"), r["prompt"])
        # Die .command-Datei startet „claude“ im Tresor-Ordner mit genau diesem Prompt (Ersatz-claude)
        bin_dir = Path(self.tmp.name) / "bin"
        bin_dir.mkdir()
        fake = bin_dir / "claude"
        fake.write_text('#!/bin/sh\npwd > "$OUT"\nprintf %s "$1" >> "$OUT"\n', encoding="utf-8")
        fake.chmod(0o755)
        out = Path(self.tmp.name) / "out.txt"
        script = cf.read_text(encoding="utf-8").split("\n", 1)[1]
        subprocess.run(["/bin/sh", "-c", script], check=True, timeout=20,
                       env={"PATH": f"{bin_dir}:/usr/bin:/bin", "HOME": self.tmp.name, "OUT": str(out)})
        got = out.read_text(encoding="utf-8")
        self.assertEqual(Path(got.split("\n", 1)[0]).resolve(), self.root.resolve())
        self.assertTrue(got.split("\n", 1)[1].startswith("# Auftrag: Tresor einrichten"))
        self.assertTrue(api.setup_prompt_preview(self.home, self.vid, {"mode": "first"})["has_last"])
        with self.assertRaises(api.ApiError):
            api.setup_prompt_preview(self.home, self.vid, {"mode": "anders"})

    def test_last_prompt_in_app_data_only(self):
        before = sorted(p.relative_to(self.root).as_posix() for p in self.root.rglob("*"))
        api.setup_prompt_remember(self.home, self.vid, {"prompt": "Mein Prompt", "mode": "followup"})
        self.assertEqual(api.setup_prompt_last(self.home, self.vid), {"prompt": "Mein Prompt", "mode": "followup"})
        f = self.home / "vaults" / self.vid / setup_prompt.LAST_FILE
        self.assertEqual(json.loads(f.read_text(encoding="utf-8"))["prompt"], "Mein Prompt")
        after = sorted(p.relative_to(self.root).as_posix() for p in self.root.rglob("*"))
        self.assertEqual(before, after)  # im Tresor ist nichts dazugekommen
        with self.assertRaises(api.ApiError):
            api.setup_prompt_remember(self.home, self.vid, {"prompt": " ", "mode": "first"})


if __name__ == "__main__":
    unittest.main()
