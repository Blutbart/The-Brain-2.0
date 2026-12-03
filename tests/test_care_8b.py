"""Stufe 8b: Gebrauchsdateien, Pflege-Ausschlüsse, dünne Seiten, fehlende Seiten, tote Quellen, Rückfluss,
ausgeblendete Funde. Keine Abhängigkeit von Datum oder Uhrzeit (Zeiten werden fest gesetzt)."""
import os
import tempfile
import unittest
from datetime import date
from pathlib import Path

from tests.helpers import make_vault
from tests.test_store import fts5_available
from thebrain import api, care, config, state
from thebrain.config import add_vault, get_vault, update_vault
from thebrain.scan import rule_matcher

TODAY = date(2026, 6, 15)


class RuleMatcherTests(unittest.TestCase):
    def test_same_rules_as_exclude(self):
        m = rule_matcher(["/raw/", "archiv/", "*.tmp.md"])
        self.assertTrue(m("raw/a.md"))
        self.assertTrue(m("raw/x/y.md"))
        self.assertFalse(m("wiki/raw/a.md"))       # /raw/ nur ab der Wurzel
        self.assertTrue(m("a/archiv/b.md"))        # archiv/ überall
        self.assertTrue(m("archiv/b.md"))
        self.assertTrue(m("x/notiz.tmp.md"))
        self.assertFalse(m("x/notiz.md"))
        self.assertFalse(rule_matcher([])("raw/a.md"))

    def test_nested_root_rule(self):
        m = rule_matcher(["/30 Brain/raw/"])
        self.assertTrue(m("30 Brain/raw/a.md"))
        self.assertFalse(m("30 Brain/wiki/a.md"))


class SourceHelperTests(unittest.TestCase):
    def test_entries_and_path_like(self):
        self.assertEqual(care.source_entries(["raw/a.md", " 'b/' ", ""]), ["raw/a.md", "b/"])
        self.assertEqual(care.source_entries("raw/a.md, raw/b.md"), ["raw/a.md", "raw/b.md"])
        yes = ["raw/conversations/", "raw/a.md", "bild.png", "raw/Mein Chat.md", "/oben/x.pdf"]
        no = ["paperless#1114", "https://example.org/a.md", "Nutzer-Angabe im Chat, 2026-11-23",
              "[[Seite]]", "Gespräch mit A/B", "", "mailto:x"]
        for e in yes:
            self.assertTrue(care.is_path_like(e), e)
        for e in no:
            self.assertFalse(care.is_path_like(e), e)

    def test_resolve_upwards_and_inside(self):
        with tempfile.TemporaryDirectory() as t:
            root = make_vault(Path(t) / "v", {"brain/raw/a.md": "x", "brain/wiki/s.md": "y", "oben.md": "z"})
            self.assertEqual(care.resolve_source(root, "brain/wiki/s.md", "raw/a.md"), "brain/raw/a.md")
            self.assertEqual(care.resolve_source(root, "brain/wiki/s.md", "raw/"), "brain/raw")
            self.assertEqual(care.resolve_source(root, "brain/wiki/s.md", "/oben.md"), "oben.md")
            self.assertIsNone(care.resolve_source(root, "brain/wiki/s.md", "raw/fehlt.md"))
            (Path(t) / "draussen.md").write_text("x")
            self.assertIsNone(care.resolve_source(root, "brain/wiki/s.md", "../../../draussen.md"))


class MissingPagesTests(unittest.TestCase):
    def test_groups_by_target(self):
        broken = [("a", "Nico"), ("b", "nico"), ("c", "Nico#Abschnitt"), ("a", "Nico"), ("d", "Einzel"),
                  ("e", "Einzel"), ("f", "Nico.md"), ("skip", "Einzel")]
        res = care.missing_pages(broken, {"a": "A"}, 3, frozenset({"skip"}))
        self.assertEqual(res["count"], 1)
        g = res["items"][0]
        self.assertEqual((g["target"], g["count"]), ("Nico", 4))
        self.assertEqual([n["id"] for n in g["notes"]], ["a", "b", "c", "f"])
        self.assertEqual(care.missing_pages(broken, {}, 2, frozenset())["count"], 2)


class HiddenTests(unittest.TestCase):
    def test_apply_hidden(self):
        lists = {"empty": {"count": 3, "items": [{"id": "a"}, {"id": "b"}, {"id": "c"}]},
                 "broken": {"count": 1, "items": [{"id": "a", "target": "x"}]},
                 "missing": {"count": 0, "items": [], "off": True}}
        out = care.apply_hidden(lists, ["empty|b", "broken|a→x", "orphans|a"])
        self.assertEqual([i["id"] for i in out["empty"]["items"]], ["a", "c"])
        self.assertEqual((out["empty"]["count"], out["empty"]["hidden"]), (2, 1))
        self.assertEqual(out["broken"]["count"], 0)
        self.assertTrue(out["missing"]["off"])
        self.assertEqual(out["empty"]["items"][0]["hide"], "a")
        self.assertEqual(lists["empty"]["count"], 3)  # Eingabe bleibt

    def test_hide_keys(self):
        self.assertEqual(care.hide_key("duplicates", {"title": " Haus "}), "t:haus")
        self.assertEqual(care.hide_key("missing_pages", {"target": "Nico.md"}), "nico")
        self.assertEqual(care.hide_key("conflicts", {"id": "a", "heading": "Widersprüche"}), "a#Widersprüche")
        self.assertEqual(care.hide_key("flow", {"folder": "P/X"}), "P/X")
        self.assertEqual(care.hide_key("sources", {"id": "a", "source": "raw/x"}), "a→raw/x")


class SettingsTests(unittest.TestCase):
    def test_defaults_and_validation(self):
        with tempfile.TemporaryDirectory() as t:
            home, root = Path(t) / "home", make_vault(Path(t) / "v", {"a.md": "# A"})
            v = add_vault(home, root)
            self.assertIn("CLAUDE.md", v.usage_files)
            self.assertEqual((v.care_thin_chars, v.care_thin_mentions, v.care_missing_min), (400, 5, 3))
            self.assertEqual((v.care_sources_field, v.intake_heading, v.status_file),
                             ("quellen", "Was ins Brain gehört", "STATUS.md"))
            v = update_vault(home, v.id, stage8b={"usage_files": ["CLAUDE.md", " ", "CLAUDE.md", "NOTES.md"],
                                                  "care_exclude": ["raw/", "/alt/"], "care_thin_chars": 300,
                                                  "care_sources_field": "", "intake_heading": "  Aufnahme ",
                                                  "status_file": ""})
            self.assertEqual(v.usage_files, ["CLAUDE.md", "NOTES.md"])
            self.assertEqual(v.care_exclude, ["raw/", "/alt/"])
            self.assertEqual((v.care_thin_chars, v.care_sources_field, v.intake_heading, v.status_file),
                             (300, "", "Aufnahme", ""))
            for bad in ({"usage_files": ["a/b.md"]}, {"care_exclude": ["../x"]}, {"care_thin_chars": 10},
                        {"care_thin_mentions": 1}, {"care_missing_min": 99}, {"care_sources_field": "a b"},
                        {"intake_heading": "x" * 81}, {"status_file": "a/STATUS.md"}, {"usage_files": "CLAUDE.md"}):
                with self.assertRaises(ValueError, msg=bad):
                    update_vault(home, v.id, stage8b=bad)
            # über die API mit denselben Schlüsseln
            d = api.update_vault(home, v.id, {"care_missing_min": 4, "status_file": "STAND.md"})
            self.assertEqual((d["care_missing_min"], d["status_file"]), (4, "STAND.md"))
            with self.assertRaises(api.ApiError):
                api.update_vault(home, v.id, {"care_thin_mentions": "viele"})

    def test_old_registry_loads_with_defaults(self):
        with tempfile.TemporaryDirectory() as t:
            home, root = Path(t) / "home", make_vault(Path(t) / "v", {"a.md": "# A"})
            v = add_vault(home, root)
            f = home / "vaults.json"
            import json
            data = json.loads(f.read_text())
            for k in config.STAGE8B_KEYS:
                data["vaults"][0].pop(k)
            f.write_text(json.dumps(data))
            self.assertEqual(get_vault(home, v.id).care_missing_min, 3)


@unittest.skipUnless(fts5_available(), "SQLite ohne FTS5")
class CareVaultTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        t = Path(self.tmp.name)
        self.home = t / "home"
        long = "Viel Text. " * 60
        self.root = make_vault(t / "v", {
            "CLAUDE.md": "@AGENTS.md\n",
            "brain/AGENTS.md": "kurz\n",
            "brain/raw/chat.md": "x",
            "brain/wiki/leer.md": "# Leer\n",
            "brain/wiki/duenn.md": "# Dünn\nNur ein kurzer Satz über die Person.\n",
            "brain/wiki/voll.md": "# Voll\n" + long,
            "brain/wiki/q.md": "---\nquellen: [raw/chat.md, raw/weg.md, paperless#12, https://x.org/a.md]\n---\n# Q\n"
                               + long,
            **{f"brain/wiki/v{i}.md": f"# V{i}\n[[duenn]] [[voll]] [[Nico]] {long}" for i in range(5)},
            "Projekte/Alpha/STATUS.md": "# Stand Alpha\nläuft\n" + long,
            "Projekte/Alpha/notiz.md": "# Alpha Notiz\n" + long,
            "Projekte/Beta/STATUS.md": "# Stand Beta\n" + long,
            "brain/wiki/alpha-projekt.md": "# Alpha-Projekt\n[[notiz]] " + long,
            "brain/wiki/gamma.md": "# Gamma\n" + long,
            "Projekte/Gamma/STATUS.md": "# Stand Gamma\n" + long,
        })
        self.vid = add_vault(self.home, self.root, catalog=False).id
        update_vault(self.home, self.vid, project_dir="Projekte")
        base = 1_700_000_000
        os.utime(self.root / "brain/wiki/alpha-projekt.md", (base, base))
        os.utime(self.root / "Projekte/Alpha/STATUS.md", (base + 3 * 86_400, base + 3 * 86_400))
        os.utime(self.root / "brain/wiki/gamma.md", (base + 86_400, base + 86_400))
        os.utime(self.root / "Projekte/Gamma/STATUS.md", (base + 86_400 + 3600, base + 86_400 + 3600))
        api.reindex(self.home, self.vid, force=True)
        self.db = api._db(self.home, self.vid)

    def lists(self):
        return api.care_view(self.home, self.vid, today=TODAY)

    def test_usage_files_never_in_care(self):
        d = self.lists()
        empty = [n["id"] for n in d["empty"]["items"]]
        self.assertIn("brain/wiki/leer", empty)
        self.assertNotIn("CLAUDE", empty)
        self.assertNotIn("brain/AGENTS", empty)
        orphans = [n["id"] for n in d["orphans"]["items"]]
        self.assertNotIn("CLAUDE", orphans)
        self.assertNotIn("Projekte/Alpha/STATUS", orphans)
        # weiterhin durchsuchbar
        self.assertIn("CLAUDE", [n["id"] for n in api.search_view(self.home, self.vid, "AGENTS")])

    def test_care_exclude_hides_but_keeps_search(self):
        self.assertIn("brain/raw/chat", [n["id"] for n in self.lists()["empty"]["items"]])
        update_vault(self.home, self.vid, stage8b={"care_exclude": ["raw/"]})
        self.assertNotIn("brain/raw/chat", [n["id"] for n in self.lists()["empty"]["items"]])
        self.assertIn("brain/raw/chat", [n["id"] for n in api.search_view(self.home, self.vid, "chat")])

    def test_thin_pages(self):
        d = self.lists()
        self.assertEqual([(n["id"], n["mentions"]) for n in d["thin"]["items"]], [("brain/wiki/duenn", 5)])
        update_vault(self.home, self.vid, stage8b={"care_thin_mentions": 6})
        self.assertEqual(self.lists()["thin"]["count"], 0)

    def test_missing_pages(self):
        d = self.lists()
        self.assertEqual([(g["target"], g["count"]) for g in d["missing_pages"]["items"]], [("Nico", 5)])
        update_vault(self.home, self.vid, stage8b={"care_missing_min": 6})
        self.assertEqual(self.lists()["missing_pages"]["count"], 0)

    def test_dead_sources(self):
        d = self.lists()
        self.assertEqual([(n["id"], n["source"]) for n in d["sources"]["items"]], [("brain/wiki/q", "raw/weg.md")])
        update_vault(self.home, self.vid, stage8b={"care_sources_field": ""})
        self.assertTrue(self.lists()["sources"]["off"])

    def test_flow(self):
        d = self.lists()
        items = {x["title"]: x for x in d["flow"]["items"]}
        self.assertEqual(set(items), {"Alpha", "Beta"})  # Gamma: Status nur 1 Stunde neuer
        self.assertEqual(items["Alpha"]["kind"], "older")
        self.assertEqual(items["Alpha"]["days"], 3)
        self.assertEqual([p["id"] for p in items["Alpha"]["pages"]], ["brain/wiki/alpha-projekt"])
        self.assertEqual(items["Beta"]["kind"], "no_page")
        update_vault(self.home, self.vid, stage8b={"status_file": ""})
        self.assertTrue(self.lists()["flow"]["off"])

    def test_hidden_findings_in_care_and_layers(self):
        st = state.load_state(self.home)
        st["care_hidden"][self.vid] = ["empty|brain/wiki/leer", "missing_pages|nico"]
        state.save_state(self.home, st)
        d = self.lists()
        self.assertNotIn("brain/wiki/leer", [n["id"] for n in d["empty"]["items"]])
        self.assertEqual(d["empty"]["hidden"], 1)
        self.assertEqual(d["missing_pages"]["count"], 0)
        lay = api.layers_view(self.home, self.vid, today=TODAY)
        self.assertEqual(lay["care"]["missing_pages"], 0)
        self.assertNotIn("brain/wiki/leer", [n["id"] for n in lay["lists"]["empty"]])


if __name__ == "__main__":
    unittest.main()


@unittest.skipUnless(fts5_available(), "SQLite ohne FTS5")
class NoteSourcesTests(unittest.TestCase):
    def test_sources_in_note_view(self):
        with tempfile.TemporaryDirectory() as t:
            home = Path(t) / "home"
            root = make_vault(Path(t) / "v", {
                "b/wiki/s.md": "---\nquellen: [raw/a.md, raw/weg.md, bild.png, raw/, paperless#3]\n---\n# S\n",
                "b/raw/a.md": "# A\n", "b/wiki/bild.png": b"\x89PNG",
            })
            vid = add_vault(home, root).id
            api.reindex(home, vid, force=True)
            n = api.note_view(home, vid, "b/wiki/s")
            self.assertEqual([(x["text"], x["kind"]) for x in n["sources"]],
                             [("raw/a.md", "note"), ("raw/weg.md", "missing"), ("bild.png", "file"),
                              ("raw/", "found"), ("paperless#3", "text")])
            self.assertEqual(n["sources"][0]["id"], "b/raw/a")
            self.assertEqual(n["sources"][2]["path"], "b/wiki/bild.png")
            update_vault(home, vid, stage8b={"care_sources_field": ""})
            self.assertEqual(api.note_view(home, vid, "b/wiki/s")["sources"], [])
