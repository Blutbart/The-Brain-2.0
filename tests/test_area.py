import tempfile
import threading
import unittest
from datetime import date
from pathlib import Path

from tests.helpers import make_vault
from tests.test_server import Client, TOKEN
from thebrain import area, config
from tests.test_store import fts5_available

TODAY = date(2026, 12, 4)


class AreaTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        base = Path(self.tmp.name)
        self.home = base / "home"
        self.root = make_vault(base / "Tresor", {"20 Wissen dienst/AGENTS.md": "# Regeln\n",
                                                  "20 Wissen dienst/wiki/start.md": "# Start\n",
                                                  "10 Projekte/a.md": "# A\n"})
        config.add_vault(self.home, self.root, "Tresor")
        self.v = config.load_registry(self.home)[0]

    def body(self, **kw):
        b = {"mode": "new", "parent": "", "name": "40 Wissen Verein", "purpose": "Alles zum Sportverein.",
             "kind": "privat", "areas": ["Mitglieder", "Termine und Fristen"]}
        b.update(kw)
        return b

    def test_slug(self):
        self.assertEqual(area.area_slug("Geld und Verträge"), "geld-und-vertraege")
        self.assertEqual(area.area_slug("  Haus & Technik "), "haus-technik")

    def test_preview_new(self):
        pv = area.preview(self.v, self.body(), TODAY)
        self.assertEqual(pv["rel"], "40 Wissen Verein")
        paths = [i["path"] for i in pv["items"]]
        for p in ("raw", "wiki", "wiki/mitglieder", "wiki/termine-und-fristen", "wiki/quellen", "wiki/archiv",
                  "AGENTS.md", "CLAUDE.md", "wiki/start.md", "wiki/index.md", "wiki/log.md",
                  "wiki/meine-arbeitsregeln.md"):
            self.assertIn(p, paths)
        self.assertTrue(all(not i["exists"] for i in pv["items"]))
        self.assertNotIn("content", pv["items"][0])
        a = pv["agents_md"]
        self.assertIn("# 40 Wissen Verein – Regeln für die KI", a)
        self.assertIn("Alles zum Sportverein.", a)
        self.assertIn("## Was ins Brain gehört", a)      # Aufnahmeregel (Überschrift wie in den Einstellungen)
        self.assertIn("6a. **Wissen über Personen:**", a)
        self.assertIn("`mitglieder/` – Mitglieder", a)
        self.assertIn("nur Privates", a)

    def test_kind_rules(self):
        d = area.preview(self.v, self.body(kind="dienstlich"), TODAY)["agents_md"]
        self.assertIn("nur Dienstliches", d)
        self.assertIn("keine Bewertungen", d)
        g = area.preview(self.v, self.body(kind="allgemein"), TODAY)["agents_md"]
        self.assertIn("zum Zweck dieses Wissensgebiets", g)

    def test_intake_heading_follows_settings(self):
        config.update_vault(self.home, self.v.id, stage8b={"intake_heading": "Aufnahme"})
        v = config.load_registry(self.home)[0]
        self.assertIn("## Aufnahme\n", area.preview(v, self.body(), TODAY)["agents_md"])

    def test_apply_new_and_care_rule(self):
        res = area.apply(self.home, self.v, self.body(hide_raw=True), TODAY)
        t = self.root / "40 Wissen Verein"
        self.assertTrue((t / "raw").is_dir())
        self.assertEqual((t / "CLAUDE.md").read_text(encoding="utf-8"), "@AGENTS.md\n")
        start = (t / "wiki/start.md").read_text(encoding="utf-8")
        self.assertIn("erstellt: 2026-12-04", start)
        self.assertIn("Alles zum Sportverein.", start)
        self.assertIn("## [2026-12-04] regel", (t / "wiki/log.md").read_text(encoding="utf-8"))
        self.assertIn("## Mitglieder", (t / "wiki/index.md").read_text(encoding="utf-8"))
        self.assertEqual(res["start_id"], "40 Wissen Verein/wiki/start")
        self.assertTrue(res["care_added"])
        self.assertIn("/40 Wissen Verein/raw/", config.load_registry(self.home)[0].care_exclude)

    def test_care_rule_not_added_when_raw_covered(self):
        config.update_vault(self.home, self.v.id, stage8b={"care_exclude": ["raw/"]})
        v = config.load_registry(self.home)[0]
        self.assertTrue(area.preview(v, self.body(), TODAY)["care_covered"])
        res = area.apply(self.home, v, self.body(hide_raw=True), TODAY)
        self.assertFalse(res["care_added"])
        self.assertEqual(config.load_registry(self.home)[0].care_exclude, ["raw/"])

    def test_new_name_taken(self):
        with self.assertRaises(FileExistsError):
            area.preview(self.v, self.body(name="10 projekte"), TODAY)

    def test_bad_names(self):
        for bad in ("a/b", ".x", "", "x:y"):
            with self.assertRaises(ValueError):
                area.preview(self.v, self.body(name=bad), TODAY)
        with self.assertRaises(ValueError):
            area.preview(self.v, self.body(parent="../x"), TODAY)
        with self.assertRaises(ValueError):
            area.preview(self.v, self.body(kind="geheim"), TODAY)

    def test_existing_keeps_files(self):
        res = area.apply(self.home, self.v, {"mode": "existing", "folder": "20 Wissen dienst", "kind": "dienstlich"}, TODAY)
        self.assertIn("AGENTS.md", res["kept"])
        self.assertIn("wiki/start.md", res["kept"])
        self.assertIn("wiki/index.md", res["created"])
        self.assertEqual((self.root / "20 Wissen dienst/AGENTS.md").read_text(encoding="utf-8"), "# Regeln\n")

    def test_existing_needs_folder(self):
        with self.assertRaises(ValueError):
            area.preview(self.v, {"mode": "existing", "folder": ""}, TODAY)
        with self.assertRaises(FileNotFoundError):
            area.preview(self.v, {"mode": "existing", "folder": "Gibt es nicht"}, TODAY)

    def test_find(self):
        found = area.find(self.v)
        self.assertEqual([a["rel"] for a in found], ["20 Wissen dienst"])
        self.assertEqual(found[0]["start_id"], "20 Wissen dienst/wiki/start")
        area.apply(self.home, self.v, self.body(parent="10 Projekte", name="Verein"), TODAY)
        self.assertEqual([a["rel"] for a in area.find(self.v)], ["10 Projekte/Verein", "20 Wissen dienst"])

    def test_folders(self):
        self.assertEqual(area.folders(self.v), ["10 Projekte", "20 Wissen dienst", "20 Wissen dienst/wiki"])

    def test_own_agents_text(self):
        area.apply(self.home, self.v, self.body(agents_md="# Eigene Regeln\n"), TODAY)
        self.assertEqual((self.root / "40 Wissen Verein/AGENTS.md").read_text(encoding="utf-8"), "# Eigene Regeln\n")


@unittest.skipUnless(fts5_available(), "SQLite ohne FTS5")
class AreaServerTests(unittest.TestCase):
    def setUp(self):
        from thebrain.server import make_server
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        base = Path(self.tmp.name)
        self.home = base / "home"
        self.root = make_vault(base / "Tresor", {"a.md": "# A\n"})
        self.vid = config.add_vault(self.home, self.root, "Tresor").id
        self.server = make_server(self.home, TOKEN, 0)
        threading.Thread(target=self.server.serve_forever, daemon=True).start()
        self.addCleanup(self.server.server_close)
        self.addCleanup(self.server.shutdown)
        self.c = Client(self.server.server_address[1])

    def test_routes(self):
        base = f"/api/v/{self.vid}/areas"
        st, r = self.c.json("GET", base)
        self.assertEqual((st, r["areas"]), (200, []))
        body = {"mode": "new", "name": "Wissen Garten", "kind": "allgemein", "areas": "Beete, Werkzeug"}
        st, pv = self.c.json("POST", base + "/preview", body)
        self.assertEqual((st, pv["rel"]), (200, "Wissen Garten"))
        st, res = self.c.json("POST", base + "/apply", body)
        self.assertEqual(st, 200)
        self.assertIn("wiki/beete", res["created"])
        st, r = self.c.json("GET", base)
        self.assertEqual([a["rel"] for a in r["areas"]], ["Wissen Garten"])
        st, err = self.c.json("POST", base + "/apply", body)
        self.assertEqual(st, 409)


if __name__ == "__main__":
    unittest.main()
