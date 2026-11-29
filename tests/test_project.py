import tempfile
import threading
import unittest
from datetime import datetime
from pathlib import Path
from unittest import mock

from tests.helpers import make_vault
from tests.test_server import Client, TOKEN
from thebrain import config, plans, project
from thebrain import vaultwrite as vw

NOW = datetime(2026, 3, 4, 5, 6)
PNG = b"\x89PNG\r\n\x1a\n" + b"\x00" * 16


class ProjectTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        base = Path(self.tmp.name)
        self.home = base / "home"
        self.root = make_vault(base / "T", {"a.md": "# A"})
        self.v = config.add_vault(self.home, self.root)
        p = plans.create_plan(self.root, self.v, "Neue App", NOW)
        img = plans.add_image(self.root, self.v, "Neue App", PNG)
        blocks = [{"type": "heading", "level": 2, "text": "Ziel"}, {"type": "text", "text": "Eine kleine App."},
                  {"type": "heading", "level": 2, "text": "Aufgabe"}, {"type": "text", "text": "- Knopf bauen"},
                  {"type": "image", "alt": "Skizze", "src": img["src"]}]
        plans.save_plan(self.root, self.v, "Neue App", blocks, p["fp"])

    def test_preview_uses_builtin_templates(self):
        pv = project.preview(self.root, self.v, "Neue App", None, [], NOW)
        self.assertEqual(pv["folder"], "Projekte/Neue App")
        self.assertFalse(pv["exists"])
        paths = [f["path"] for f in pv["files"]]
        self.assertEqual(paths, ["Projekte/Neue App/CLAUDE.md", "Projekte/Neue App/STATUS.md", "Projekte/Neue App/PLANUNG.md"])
        claude, status, planung = (f["content"] for f in pv["files"])
        self.assertIn("# Neue App", claude)
        self.assertIn("Eine kleine App.", claude)
        self.assertIn("04.03.2026", status)
        self.assertIn("- Knopf bauen", status)
        self.assertNotIn("{{", claude + status)
        self.assertIn("](<../../Vorplanung/Neue App-bilder/bild-1.png>)", planung)
        self.assertIn("typ: vorplanung", planung)
        self.assertFalse((self.root / "Projekte").exists())  # Vorschau schreibt nichts

    def test_preview_uses_vault_templates(self):
        make_vault(self.root, {"Vorlagen/Projekt-CLAUDE.md": "Eigen: {{titel}} / {{ziel}}",
                               "Vorlagen/Skills/mein-skill.md": "Tu das."})
        pv = project.preview(self.root, self.v, "Neue App", "Anderer Name", ["mein-skill", "uebergabe"], NOW)
        self.assertEqual(pv["folder"], "Projekte/Anderer Name")
        files = {f["path"]: f for f in pv["files"]}
        self.assertEqual(files["Projekte/Anderer Name/CLAUDE.md"]["content"], "Eigen: Neue App / Eine kleine App.")
        self.assertEqual(files["Projekte/Anderer Name/CLAUDE.md"]["source"], "Tresor-Vorlage")
        self.assertEqual(files["Projekte/Anderer Name/STATUS.md"]["source"], "eingebaut")
        own = files["Projekte/Anderer Name/.claude/skills/mein-skill/SKILL.md"]["content"]
        self.assertTrue(own.startswith("---\nname: mein-skill\n"))
        self.assertIn("Tu das.", own)
        self.assertIn("name: uebergabe", files["Projekte/Anderer Name/.claude/skills/uebergabe/SKILL.md"]["content"])
        self.assertIn("mein-skill", [s["name"] for s in pv["skills"]])

    def test_create_writes_all(self):
        res = project.create(self.root, self.v, "Neue App", None, ["tests-vor-push"], NOW)
        self.assertEqual(len(res["files"]), 4)
        base = self.root / "Projekte" / "Neue App"
        for rel in ("CLAUDE.md", "STATUS.md", "PLANUNG.md", ".claude/skills/tests-vor-push/SKILL.md"):
            self.assertTrue((base / rel).is_file(), rel)

    def test_create_refuses_existing_folder(self):
        make_vault(self.root, {"Projekte/neue app/eigen.md": "meins"})
        with self.assertRaises(FileExistsError):
            project.create(self.root, self.v, "Neue App", None, [], NOW)
        self.assertEqual(sorted(p.name for p in (self.root / "Projekte" / "neue app").iterdir()), ["eigen.md"])

    def test_create_rolls_back_on_error(self):
        real = vw.create_file
        calls = []

        def flaky(root, rel, data):
            calls.append(rel)
            if len(calls) == 3:
                raise OSError("Platte voll")
            return real(root, rel, data)
        with mock.patch.object(vw, "create_file", flaky):
            with self.assertRaises(OSError):
                project.create(self.root, self.v, "Neue App", None, ["uebergabe"], NOW)
        self.assertFalse((self.root / "Projekte" / "Neue App").exists())

    def test_skill_names_checked(self):
        for bad in (["../x"], ["Gross"], ["gibts-nicht"], "uebergabe", [3]):
            with self.assertRaises(ValueError, msg=repr(bad)):
                project.preview(self.root, self.v, "Neue App", None, bad, NOW)
        # Namen werden zu sicheren Ordnernamen, nie zu Pfaden
        self.assertEqual(project.preview(self.root, self.v, "Neue App", "..", [], NOW)["folder"], "Projekte/Ohne Titel")
        self.assertEqual(project.preview(self.root, self.v, "Neue App", "../a/b", [], NOW)["folder"], "Projekte/a b")


class ProjectRouteTests(unittest.TestCase):
    def setUp(self):
        from thebrain.server import make_server
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        base = Path(self.tmp.name)
        self.home = base / "home"
        self.root = make_vault(base / "T", {"a.md": "# A"})
        self.v = config.add_vault(self.home, self.root)
        plans.create_plan(self.root, self.v, "P", NOW)
        self.server = make_server(self.home, TOKEN, 0)
        threading.Thread(target=self.server.serve_forever, daemon=True).start()
        self.addCleanup(self.server.server_close)
        self.addCleanup(self.server.shutdown)
        self.c = Client(self.server.server_address[1])

    def test_routes(self):
        base = f"/api/v/{self.v.id}/plan/project"
        st, pv = self.c.json("POST", base + "/preview?id=P", {"skills": ["uebergabe"]})
        self.assertEqual((st, pv["folder"], len(pv["files"])), (200, "Projekte/P", 4))
        st, res = self.c.json("POST", base + "?id=P", {"skills": ["uebergabe"]})
        self.assertEqual(st, 200)
        self.assertTrue((self.root / "Projekte/P/CLAUDE.md").is_file())
        st, err = self.c.json("POST", base + "?id=P", {})
        self.assertEqual(st, 409)
        self.assertIn("gibt es schon", err["error"])
        st, _ = self.c.json("POST", base + "?id=P", {"skills": ["../böse"]})
        self.assertEqual(st, 400)


if __name__ == "__main__":
    unittest.main()
