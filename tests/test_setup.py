import tempfile
import threading
import unittest
from pathlib import Path

from tests.helpers import make_vault
from tests.test_server import Client, TOKEN
from thebrain import config, setup
from tests.test_store import fts5_available


class SetupTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.base = Path(self.tmp.name)
        self.home = self.base / "home"
        self.desk = self.base / "Schreibtisch"
        self.desk.mkdir()

    def test_templates_listed(self):
        ids = [t["id"] for t in setup.list_templates()]
        self.assertEqual(ids, ["second-brain", "einfach", "leer"])
        sb = setup.list_templates()[0]
        self.assertEqual(sb["folders"], ["00 Posteingang", "05 Vorplanung", "10 Projekte", "20 Wissen/Quellen",
                                        "20 Wissen/Wiki", "80 Archiv", "90 Vorlagen"])
        self.assertIn("{{name}}", sb["claude_md"])

    def test_preview_new_folder(self):
        pv = setup.preview(self.home, "new", str(self.desk), "Mein Wissen", "second-brain")
        self.assertEqual(pv["root"], str(self.desk / "Mein Wissen"))
        self.assertTrue(pv["new_root"])
        paths = [i["path"] for i in pv["items"]]
        self.assertIn("00 Posteingang", paths)
        self.assertIn("CLAUDE.md", paths)
        self.assertIn("90 Vorlagen/Projekt-CLAUDE.md", paths)
        self.assertFalse(any(i["exists"] for i in pv["items"]))
        self.assertTrue(pv["claude_md"].startswith("# Mein Wissen"))
        self.assertFalse((self.desk / "Mein Wissen").exists())  # Vorschau schreibt nichts

    def test_apply_creates_and_registers(self):
        res = setup.apply(self.home, "new", str(self.desk), "Mein Wissen", "second-brain", "# Eigene Regeln\n")
        root = self.desk / "Mein Wissen"
        for f in ("00 Posteingang", "05 Vorplanung", "10 Projekte", "20 Wissen/Quellen", "20 Wissen/Wiki", "80 Archiv",
                  "90 Vorlagen"):
            self.assertTrue((root / f).is_dir(), f)
        self.assertEqual((root / "CLAUDE.md").read_text(encoding="utf-8"), "# Eigene Regeln\n")
        v = config.get_vault(self.home, res["vault_id"])
        self.assertEqual(v.name, "Mein Wissen")
        self.assertEqual(Path(v.path), root.resolve())
        self.assertEqual((v.inbox_dir, v.plan_dir, v.project_dir, v.template_dir),
                         ("00 Posteingang", "05 Vorplanung", "10 Projekte", "90 Vorlagen"))
        self.assertIn("**20 Wissen/Quellen**", setup.TEMPLATES["second-brain"]["claude_md"])
        with self.assertRaises(ValueError):  # zweites Mal: schon eingebunden oder Name vergeben
            setup.apply(self.home, "existing", str(root), None, "leer")

    def test_apply_keeps_existing_files(self):
        old = make_vault(self.base / "Alt", {"CLAUDE.md": "MEINS", "Notizen/a.md": "# A"})
        pv = setup.preview(self.home, "existing", str(old), None, "einfach")
        exists = {i["path"]: i["exists"] for i in pv["items"]}
        self.assertTrue(exists["CLAUDE.md"])
        self.assertTrue(exists["Notizen"])
        self.assertFalse(exists["Archiv"])
        res = setup.apply(self.home, "existing", str(old), None, "einfach")
        self.assertEqual((old / "CLAUDE.md").read_text(encoding="utf-8"), "MEINS")
        self.assertEqual((old / "Notizen/a.md").read_text(encoding="utf-8"), "# A")
        self.assertIn("CLAUDE.md", res["kept"])
        self.assertIn("Archiv", res["created"])
        self.assertEqual(config.get_vault(self.home, res["vault_id"]).name, "Alt")

    def test_new_name_checked(self):
        for bad in ("", "  ", "a/b", "../x", ".versteckt", "a:b", None):
            with self.assertRaises(ValueError, msg=repr(bad)):
                setup.preview(self.home, "new", str(self.desk), bad, "leer")
        (self.desk / "Vorhanden").mkdir()
        with self.assertRaises(FileExistsError):
            setup.preview(self.home, "new", str(self.desk), "vorhanden", "leer")
        with self.assertRaises(ValueError):
            setup.preview(self.home, "new", "relativ/pfad", "X", "leer")
        with self.assertRaises(ValueError):
            setup.preview(self.home, "new", str(self.desk), "X", "gibts-nicht")
        with self.assertRaises(FileNotFoundError):
            setup.preview(self.home, "existing", str(self.base / "fehlt"), None, "leer")


@unittest.skipUnless(fts5_available(), "SQLite ohne FTS5")
class SetupRouteTests(unittest.TestCase):
    def setUp(self):
        from thebrain.server import make_server
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.base = Path(self.tmp.name)
        self.home = self.base / "home"
        self.server = make_server(self.home, TOKEN, 0)
        threading.Thread(target=self.server.serve_forever, daemon=True).start()
        self.addCleanup(self.server.server_close)
        self.addCleanup(self.server.shutdown)
        self.c = Client(self.server.server_address[1])

    def test_routes(self):
        st, t = self.c.json("GET", "/api/setup/templates")
        self.assertEqual((st, len(t["templates"])), (200, 3))
        body = {"mode": "new", "path": str(self.base), "name": "Neu", "template": "einfach"}
        st, pv = self.c.json("POST", "/api/setup/preview", body)
        self.assertEqual((st, pv["name"]), (200, "Neu"))
        st, v = self.c.json("POST", "/api/setup/apply", body)
        self.assertEqual(st, 200)
        self.assertEqual(v["id"], "neu")
        self.assertIn("Posteingang", v["created"])
        self.assertIsNotNone(v["report"])
        st, err = self.c.json("POST", "/api/setup/apply", body)
        self.assertEqual(st, 409)


if __name__ == "__main__":
    unittest.main()
