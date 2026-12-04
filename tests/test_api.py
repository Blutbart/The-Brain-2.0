import hashlib
import os
import tempfile
import unicodedata
import unittest
from pathlib import Path

from tests.helpers import make_vault
from tests.test_store import fts5_available
from thebrain import api, config, pdftext, state, vaultwrite

NFD_DIR = unicodedata.normalize("NFD", "Ördner")
FILES = {
    "Start.md": "---\ntitel: Start\ntags: [a, b]\nstatus: offen\n---\n# Start\nSiehe [[Haus]] und ![[Bild 1.png]]\n\n## Teil\n",
    "Haus.md": "# Haus\nZurück zu [[Start]]. <b>Haus</b> steht hier.",
    "unter/Garten.md": "# Garten\n[[Haus]]",
    f"{NFD_DIR}/" + unicodedata.normalize("NFD", "Ä b#c?.md"): "# Sonder\n[[Start]]",
    f"{NFD_DIR}/Bild 1.png": b"\x89PNG\r\n\x1a\nbild",
    "zzz/aaa.md": "# aaa",
}


def tree_hash(root):
    return {p.relative_to(root).as_posix(): hashlib.sha256(p.read_bytes()).hexdigest()
            for p in sorted(Path(root).rglob("*")) if p.is_file()}


@unittest.skipUnless(fts5_available(), "SQLite ohne FTS5")
class ApiTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        base = Path(self.tmp.name)
        self.home = base / "home"
        self.root = make_vault(base / "Tresor", FILES)
        self.v = api.add_vault(self.home, str(self.root), catalog=False)
        self.vid = self.v["id"]

    def test_list_vaults(self):
        vs = api.list_vaults(self.home)
        self.assertEqual(len(vs), 1)
        v = vs[0]
        self.assertEqual(set(v), {"id", "name", "path", "exclude", "cluster_depth", "cluster_min_size", "cluster_mode",
                                  "catalog", "indexed", "report", "watch", "inbox_dir", "plan_dir", "project_dir",
                              "template_dir", "review_field", "daily_dir", "pdf_search", "backup", "backup_keep", "ocr",
                          "care_required", "care_updated_field", "care_stale_months", "care_conflict_word",
                          "comment_dir", "check_max", "usage_files", "care_exclude", "care_thin_chars",
                      "care_thin_mentions", "care_missing_min", "care_sources_field", "intake_heading",
                      "status_file"})
        self.assertTrue(v["indexed"])
        self.assertFalse(v["catalog"])
        self.assertEqual(v["report"]["notes"], 5)

    def test_add_vault_without_catalog_writes_nothing(self):
        other = make_vault(Path(self.tmp.name) / "Zwei", {"a.md": "# A", "b/c.md": "x"})
        before = tree_hash(other)
        api.add_vault(self.home, str(other), catalog=False)
        self.assertEqual(tree_hash(other), before)
        with self.assertRaises(api.ApiError) as cm:
            api.add_vault(self.home, str(other))
        self.assertEqual(cm.exception.status, 400)

    def test_update_and_remove_vault(self):
        self.assertEqual(api.list_vaults(self.home)[0]["cluster_mode"], "folder")
        self.assertEqual(api.update_vault(self.home, self.vid, {"cluster_mode": "tag"})["cluster_mode"], "tag")
        with self.assertRaises(api.ApiError) as cm:
            api.update_vault(self.home, self.vid, {"cluster_mode": "link"})
        self.assertEqual(cm.exception.status, 400)
        v = api.update_vault(self.home, self.vid, {"name": "Neu", "exclude": ["/zzz/"], "bogus": 1})
        self.assertEqual((v["name"], v["exclude"]), ("Neu", ["/zzz/"]))
        with self.assertRaises(api.ApiError) as cm:
            api.update_vault(self.home, self.vid, {"cluster_depth": 99})
        self.assertEqual(cm.exception.status, 400)
        api.remove_vault(self.home, self.vid)
        self.assertEqual(api.list_vaults(self.home), [])
        with self.assertRaises(api.ApiError) as cm:
            api.remove_vault(self.home, self.vid)
        self.assertEqual(cm.exception.status, 404)

    def test_note_view_renders_and_backlinks(self):
        n = api.note_view(self.home, self.vid, "Haus")
        self.assertEqual(n["title"], "Haus")
        self.assertEqual(n["path"], "Haus.md")
        self.assertEqual(n["folder"], "")
        self.assertIn("&lt;b&gt;Haus&lt;/b&gt;", n["html"])
        self.assertIn('data-note="Start"', n["html"])
        self.assertEqual([b["id"] for b in n["backlinks"]], ["unter/Garten", "Start"])
        s = api.note_view(self.home, self.vid, "Start")
        self.assertIn(["status", "offen"], s["properties"])
        self.assertIn(["tags", "a, b"], s["properties"])
        self.assertEqual(s["tags"], ["a", "b"])
        self.assertEqual(s["headings"], [[1, "Start", "start"], [2, "Teil", "teil"]])
        self.assertIn(f'src="/api/v/{self.vid}/file/%C3%96rdner/Bild%201.png"', s["html"])
        for key in ("id", "title", "path", "folder", "tags", "properties", "html", "headings", "backlinks", "warnings"):
            self.assertIn(key, s)

    def test_note_view_words_minutes_link(self):
        n = api.note_view(self.home, self.vid, "Haus")
        self.assertGreater(n["words"], 0)
        self.assertEqual(n["words"], api.note_view(self.home, self.vid, "Haus")["words"])
        self.assertEqual(n["minutes"], 1)
        self.assertEqual(n["link"], "[[Haus]]")
        self.assertEqual(Path(n["abs_path"]).resolve(), (self.root / "Haus.md").resolve())
        self.assertEqual([api.reading_minutes(w) for w in (0, 1, 200, 201, 1000)], [1, 1, 1, 2, 5])

    def test_link_ambiguous_uses_path(self):
        ids = ["a/Haus", "b/haus", "Garten"]
        self.assertEqual(api.wikilink_for("a/Haus", ids), "[[a/Haus]]")
        self.assertEqual(api.wikilink_for("Garten", ids), "[[Garten]]")

    def test_orphans_view(self):
        d = api.orphans_view(self.home, self.vid)
        self.assertEqual([(o["id"], o["out"]) for o in d["orphans"]],
                         [("zzz/aaa", 0), ("unter/Garten", 1), ("Ördner/Ä b#c?", 1)])
        self.assertEqual(d["total"], 5)

    def test_note_view_missing_file_404(self):
        (self.root / "Haus.md").unlink()
        with self.assertRaises(api.ApiError) as cm:
            api.note_view(self.home, self.vid, "Haus")
        self.assertEqual(cm.exception.status, 404)
        self.assertEqual(cm.exception.message, "Notiz nicht mehr vorhanden, bitte neu einlesen.")
        with self.assertRaises(api.ApiError) as cm:
            api.note_view(self.home, self.vid, "gibtsnicht")
        self.assertEqual(cm.exception.status, 404)
        with self.assertRaises(api.ApiError) as cm:
            api.note_view(self.home, "andererTresor", "Haus")
        self.assertEqual(cm.exception.status, 404)

    def test_note_view_umlaut_hash_question_mark(self):
        n = api.note_view(self.home, self.vid, "Ördner/Ä b#c?")
        self.assertEqual(n["title"], "Sonder")
        self.assertEqual(n["folder"], "Ördner")
        self.assertIn('data-note="Start"', n["html"])

    def test_tree_view_sorted_nested(self):
        t = api.tree_view(self.home, self.vid)
        self.assertEqual([f["name"] for f in t["folders"]], ["Ördner", "unter", "zzz"])
        self.assertEqual([n["id"] for n in t["notes"]], ["Haus", "Start"])
        self.assertEqual(t["folders"][0]["path"], "Ördner")
        self.assertEqual(t["folders"][0]["notes"], [{"id": "Ördner/Ä b#c?", "title": "Sonder"}])

    def test_search_view_escapes_then_marks(self):
        hits = api.search_view(self.home, self.vid, "Haus")
        haus = [h for h in hits if h["id"] == "Haus"][0]
        self.assertIn("&lt;b&gt;<mark>Haus</mark>&lt;/b&gt;", haus["snippet_html"])
        self.assertEqual(set(haus), {"kind", "id", "title", "folder", "snippet_html"})
        self.assertEqual(api.search_view(self.home, self.vid, ""), [])

    def test_progress_view_idle(self):
        p = api.progress_view(self.home, self.vid)
        self.assertEqual(p, {"running": False, "done": 5, "total": 5, "gen": 1})
        other = make_vault(Path(self.tmp.name) / "Leer", {"a.txt": "x"})
        vid = config.add_vault(self.home, other).id
        self.assertEqual(api.progress_view(self.home, vid), {"running": False, "done": 0, "total": 0, "gen": 0})

    def test_progress_has_generation(self):
        self.assertEqual(api.progress_view(self.home, self.vid)["gen"], 1)
        api.reindex(self.home, self.vid, force=True)
        self.assertEqual(api.progress_view(self.home, self.vid)["gen"], 2)
        api.reindex(self.home, self.vid, clock=lambda: 0.0)  # gedrosselt: kein neuer Lauf
        api.reindex(self.home, self.vid, clock=lambda: 1.0)
        self.assertEqual(api.progress_view(self.home, self.vid)["gen"], 3)
        with self.assertRaises(api.ApiError) as cm:
            api.progress_view(self.home, "gibtsnicht")
        self.assertEqual(cm.exception.status, 404)

    def test_progress_view_while_running(self):
        import threading
        from unittest import mock
        from thebrain.indexer import run_index as real_run
        started, release = threading.Event(), threading.Event()

        def slow_run(home, vid, progress=None):
            def cb(done, total):
                progress(done, total)
                if done == 0:
                    started.set()
                    release.wait(10)
            return real_run(home, vid, progress=cb)

        with mock.patch.object(api, "run_index", slow_run):
            t = threading.Thread(target=api.reindex, args=(self.home, self.vid), kwargs={"force": True})
            t.start()
            try:
                self.assertTrue(started.wait(10))
                self.assertEqual(api.progress_view(self.home, self.vid), {"running": True, "done": 0, "total": 5, "gen": 1})
            finally:
                release.set()
                t.join(10)
        self.assertEqual(api.progress_view(self.home, self.vid), {"running": False, "done": 5, "total": 5, "gen": 2})

    def test_search_without_index_409(self):
        (self.home / "vaults" / self.vid / "index.sqlite").unlink()
        with self.assertRaises(api.ApiError) as cm:
            api.search_view(self.home, self.vid, "haus")
        self.assertEqual(cm.exception.status, 409)
        self.assertEqual(cm.exception.message, api.REINDEX_HINT)

    def test_home_view(self):
        h = api.home_view(self.home, self.vid)
        self.assertEqual(h["stats"]["notes"], 5)
        self.assertTrue(h["clusters"])
        c = h["clusters"][0]
        self.assertEqual(set(c), {"id", "label", "count", "top"})
        self.assertLessEqual(len(c["top"]), 8)

    def test_resolve_file_rejects_traversal_and_symlink(self):
        path, ctype = api.resolve_file(self.home, self.vid, "Ördner/Bild 1.png")
        self.assertEqual(ctype, "image/png")
        self.assertEqual(path.read_bytes()[:4], b"\x89PNG")
        outside = Path(self.tmp.name) / "geheim.png"
        outside.write_bytes(b"x")
        os.symlink(outside, self.root / "link.png")
        for bad in ["../geheim.png", "/etc/hosts", "link.png", "Haus.md", "Ördner/../../geheim.png",
                    "fehlt.png", "a\\b.png", "x\x00.png"]:
            with self.assertRaises(api.ApiError, msg=bad) as cm:
                api.resolve_file(self.home, self.vid, bad)
            self.assertEqual(cm.exception.status, 404)

    def test_reindex_throttle_with_fake_clock(self):
        api._last_run.clear()  # Lauf aus setUp nutzte die echte Uhr
        times = iter([1000.0, 1010.0, 1010.0, 1100.0])
        clock = lambda: next(times)
        r1 = api.reindex(self.home, self.vid, clock=clock)
        self.assertFalse(r1["skipped"])
        self.assertEqual(r1["report"]["notes"], 5)
        self.assertTrue(api.reindex(self.home, self.vid, clock=clock)["skipped"])
        self.assertFalse(api.reindex(self.home, self.vid, clock=clock, force=True)["skipped"])
        self.assertFalse(api.reindex(self.home, self.vid, clock=clock)["skipped"])

    def test_reindex_report_without_timestamps(self):
        import json
        api.reindex(self.home, self.vid, force=True)
        rep = json.loads((self.home / "vaults" / self.vid / "report.json").read_text(encoding="utf-8"))
        self.assertEqual(set(rep), {"notes", "edges", "broken", "ambiguous", "skipped", "warnings", "catalog", "seconds"})


LAYER_FILES = {
    "CLAUDE.md": "# Anweisungen\n[[Haus]] #regel",
    "sub/SKILL.md": "# Skill\n[[Haus]] #regel #werkzeug",
    "sub/AGENTS.md": "# Agenten\n[[Haus]]",
    "Vorlagen/a.md": "# Vorlage A\n[[Haus]] [[gibtsnicht]]",
    "Vorlagen/b.md": "# Vorlage B\n[[a]]",
    "Vorlagen/c.md": "# Vorlage C\n[[a]] #regel",
    "Haus.md": "---\ntags: [haus, regel]\n---\n# Haus\nDas **Haus** hat [[Garten|einen Garten]] und <b>Fett</b>.\n\nZweiter Absatz.",
    "Garten.md": "# Garten\n" + "Wort " * 200,
    "Waise.md": "# Waise\nNiemand verweist hierher. #a #b #c #d #e #f #g",
    "bild.png": b"\x89PNG\r\n\x1a\nbild",
    "doc.pdf": b"%PDF-1.4",
}


@unittest.skipUnless(fts5_available(), "SQLite ohne FTS5")
class OverviewApiTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        base = Path(self.tmp.name)
        self.home = base / "home"
        self.root = make_vault(base / "Schichten", LAYER_FILES)
        self.vid = api.add_vault(self.home, str(self.root), catalog=False)["id"]
        self.data = self.home / "vaults" / self.vid

    def _json(self, name):
        import json
        return json.loads((self.data / name).read_text(encoding="utf-8"))

    def test_overview_view_matches_layout(self):
        o = api.overview_view(self.home, self.vid)
        lay, g = self._json("layout.json"), self._json("graph.json")
        self.assertTrue(o["indexed"])
        self.assertEqual(o["name"], "Schichten")
        self.assertEqual(o["stats"], g["stats"])
        self.assertEqual(o["center_r"], lay["center_r"])
        self.assertEqual(o["clusters"], lay["clusters"])
        pos = {n["id"]: n for n in lay["nodes"]}
        gnodes = {n["id"]: n for n in g["nodes"]}
        self.assertEqual([n["id"] for n in o["nodes"]], sorted(gnodes))
        for n in o["nodes"]:
            self.assertEqual(set(n), {"id", "title", "c", "in", "x", "y", "s"})
            self.assertEqual((n["x"], n["y"], n["s"]), (pos[n["id"]]["x"], pos[n["id"]]["y"], pos[n["id"]]["s"]))
            self.assertEqual(o["clusters"][n["c"]]["id"], gnodes[n["id"]]["cluster"])
            self.assertEqual((n["title"], n["in"]), (gnodes[n["id"]]["title"], gnodes[n["id"]]["in"]))

    def test_overview_without_layout_file_computes_it(self):
        before = api.overview_view(self.home, self.vid)
        (self.data / "layout.json").unlink()
        self.assertEqual(api.overview_view(self.home, self.vid), before)

    def test_overview_other_shapes(self):
        ring = api.overview_view(self.home, self.vid)
        self.assertEqual(ring["shape"], "ring")
        self.assertEqual(api.overview_view(self.home, self.vid, "quatsch"), ring)
        for shape in ("band", "brain", "constellation"):
            o = api.overview_view(self.home, self.vid, shape)
            self.assertEqual(o["shape"], shape)
            self.assertEqual([n["id"] for n in o["nodes"]], [n["id"] for n in ring["nodes"]])
            self.assertEqual(o["edges"], ring["edges"])
            self.assertEqual(api.overview_view(self.home, self.vid, shape), o)  # aus dem Zwischenspeicher gleich
        brain = api.overview_view(self.home, self.vid, "brain")
        self.assertIn("outline", brain)
        self.assertIn("sat_r", brain)
        # nichts davon landet in den App-Daten: layout.json bleibt der Ring
        self.assertNotIn("shape", self._json("layout.json"))

    def test_overview_edges_as_indices(self):
        o = api.overview_view(self.home, self.vid)
        ids = [n["id"] for n in o["nodes"]]
        pairs = {(ids[i], ids[j]) for i, j in o["edges"]}
        self.assertEqual(pairs, {tuple(e) for e in self._json("graph.json")["edges"]})
        self.assertIn(("CLAUDE", "Haus"), pairs)
        self.assertTrue(all(isinstance(i, int) for e in o["edges"] for i in e))

    def test_overview_not_indexed(self):
        (self.data / "graph.json").unlink()
        self.assertEqual(api.overview_view(self.home, self.vid), {"indexed": False, "name": "Schichten"})
        self.assertEqual(api.layers_view(self.home, self.vid), {"indexed": False, "name": "Schichten"})
        with self.assertRaises(api.ApiError) as cm:
            api.overview_view(self.home, "gibtsnicht")
        self.assertEqual(cm.exception.status, 404)

    def test_preview_excerpt_plain_and_short(self):
        p = api.preview_view(self.home, self.vid, "Haus")
        self.assertEqual(set(p), {"id", "title", "path", "cluster", "tags", "excerpt", "out", "back"})
        self.assertEqual((p["id"], p["title"], p["path"]), ("Haus", "Haus", "Haus.md"))
        self.assertEqual(p["excerpt"], "Das Haus hat einen Garten und <b>Fett</b>.")
        self.assertEqual(p["tags"], ["haus", "regel"])
        self.assertEqual(p["out"], [{"id": "Garten", "title": "Garten"}])
        self.assertEqual([b["id"] for b in p["back"]], ["sub/AGENTS", "CLAUDE", "sub/SKILL", "Vorlagen/a"])
        self.assertEqual(p["cluster"], "Schichten")
        g = api.preview_view(self.home, self.vid, "Garten")
        self.assertLessEqual(len(g["excerpt"]), 280)
        self.assertTrue(g["excerpt"].startswith("Wort Wort"))
        self.assertTrue(g["excerpt"].endswith("…"))
        self.assertNotIn("<", g["excerpt"])

    def test_preview_missing_file_404(self):
        (self.root / "Haus.md").unlink()
        for nid in ("Haus", "gibtsnicht"):
            with self.assertRaises(api.ApiError) as cm:
                api.preview_view(self.home, self.vid, nid)
            self.assertEqual(cm.exception.status, 404)
            self.assertEqual(cm.exception.message, api.STALE)

    def test_layers_counts(self):
        lay = api.layers_view(self.home, self.vid)
        self.assertTrue(lay["indexed"])
        self.assertEqual(lay["instructions"], {"claude_md": 1, "agents_md": 1, "skills": 1, "templates": 3})
        g = self._json("graph.json")
        usage = {"CLAUDE", "sub/AGENTS"}  # Stufe 8b: Gebrauchsdateien zählen in der Pflege nicht
        self.assertEqual(lay["care"], {"edges": g["stats"]["edges"], "broken": 1, "ambiguous": 0,
                                       "orphans": sum(1 for n in g["nodes"] if n["in"] == 0 and n["id"] not in usage),
                                       "assets": 2, "duplicates": 0, "missing": None, "stale": 0, "empty": 1,
                                       "conflicts": 0, "thin": 0, "sources": 0, "flow": 0, "missing_pages": 0})
        self.assertEqual([n["id"] for n in lay["lists"]["empty"]], ["Vorlagen/b"])
        self.assertIn("Waise", [n["id"] for n in g["nodes"] if n["in"] == 0])
        self.assertEqual(lay["base"], {"name": "Schichten", "notes": 9, "clusters": g["stats"]["clusters"]})
        total = sum(c["count"] for c in lay["clusters"])
        self.assertEqual(total, 9)
        for c in lay["clusters"]:
            self.assertEqual(set(c), {"id", "label", "count", "in"})
            self.assertEqual(len(c["in"]), c["count"])
            self.assertEqual(c["in"], sorted(c["in"], reverse=True))
        counts = [c["count"] for c in lay["clusters"]]
        self.assertEqual(counts, sorted(counts, reverse=True))
        names = [c["name"] for c in lay["connections"]]
        self.assertEqual(names, ["Claude Code", "Claude API", "Schlüsselbund", "Paperless", "Kalender"])
        self.assertFalse(any("ab Stufe 4" in c["status"] for c in lay["connections"]))

    def test_layers_connections_show_key_state(self):
        # Abnahme A8: echter Stand statt „–“; der Schlüssel selbst taucht nie auf
        calls = []

        def runner(args, input_text=None):
            calls.append(args)
            return (0 if have else 44), ""
        for have in (True, False):
            con = {c["name"]: c for c in api.layers_view(self.home, self.vid, runner)["connections"]}
            self.assertEqual(con["Claude API"]["ok"], have)
            self.assertEqual(con["Schlüsselbund"]["ok"], have)
            self.assertIn("Schlüssel hinterlegt" if have else "Kein Schlüssel", con["Schlüsselbund"]["status"])
            self.assertEqual(con["Claude API"]["href"], "#/einstellungen/prompt")
            self.assertIsNone(con["Paperless"]["ok"])
            for c in con.values():
                self.assertEqual(set(c), {"name", "ok", "status", "href"})
        self.assertTrue(all("-w" not in a for a in calls))  # nur nachsehen, nie auslesen

    def test_layers_lists_for_every_tile(self):
        # Abnahme A7: jede Kachel klappt eine Liste auf
        lists = api.layers_view(self.home, self.vid, lambda a, i=None: (44, ""))["lists"]
        ins = lists["instructions"]
        self.assertEqual([x["path"] for x in ins["claude_md"]], ["CLAUDE.md"])
        self.assertEqual([x["path"] for x in ins["agents_md"]], ["sub/AGENTS.md"])
        self.assertEqual([x["path"] for x in ins["skills"]], ["sub/SKILL.md"])
        self.assertEqual([x["path"] for x in ins["templates"]], ["Vorlagen/a.md", "Vorlagen/b.md", "Vorlagen/c.md"])
        self.assertEqual(ins["claude_md"][0], {"id": "CLAUDE", "title": "Anweisungen", "path": "CLAUDE.md"})
        self.assertEqual([x["id"] for x in lists["tags"]["regel"]], ["CLAUDE", "Haus", "sub/SKILL", "Vorlagen/c"])
        self.assertEqual(lists["assets"], ["bild.png", "doc.pdf"])
        self.assertEqual(lists["ambiguous"], [])

    def test_layers_lists_broken_and_orphans(self):
        lay = api.layers_view(self.home, self.vid)
        g = self._json("graph.json")
        titles = {n["id"]: n["title"] for n in g["nodes"]}
        self.assertEqual(lay["lists"]["broken"],
                         [{"id": s, "title": titles[s], "target": t, "hide": f"{s}→{t}"} for s, t in g["broken"]])
        usage = {"CLAUDE", "sub/AGENTS"}
        orphans = sorted((n for n in g["nodes"] if n["in"] == 0 and n["id"] not in usage),
                         key=lambda n: (api.sort_key(n["title"]), n["id"]))
        self.assertEqual(lay["lists"]["orphans"], [{"id": n["id"], "title": n["title"], "hide": n["id"]} for n in orphans])
        self.assertIn("Waise", [n["id"] for n in lay["lists"]["orphans"]])

    def test_layers_lists_capped(self):
        import json
        f = self.data / "graph.json"
        g = json.loads(f.read_text(encoding="utf-8"))
        g["nodes"] = [{"id": f"n{i:04}", "title": f"N {i}", "cluster": "", "in": 0, "tags": []} for i in range(700)]
        g["broken"] = [[f"n{i:04}", "weg"] for i in range(700)]
        f.write_text(json.dumps(g), encoding="utf-8")
        lists = api.layers_view(self.home, self.vid)["lists"]
        self.assertEqual((len(lists["broken"]), len(lists["orphans"])), (api.LIST_MAX, api.LIST_MAX))

    def test_layers_tags_top6(self):
        tags = api.layers_view(self.home, self.vid)["tags"]
        self.assertEqual(len(tags), 6)
        self.assertEqual(tags[0], ["regel", 4])
        self.assertEqual(tags[1:], [["a", 1], ["b", 1], ["c", 1], ["d", 1], ["e", 1]])


class StateTests(unittest.TestCase):
    def test_state_roundtrip_and_limits(self):
        with tempfile.TemporaryDirectory() as t, tempfile.TemporaryDirectory() as v:
            home = Path(t)
            self.assertEqual(state.load_state(home), state.save_state(home, {}))
            for name in ("a", "b"):
                config.add_vault(home, make_vault(Path(v) / name, {"x.md": "x"}))
            saved = state.save_state(home, {"active_vault": "a", "recent": {"a": [f"n{i}" for i in range(25)]},
                                            "bogus": 1})
            self.assertEqual(len(saved["recent"]["a"]), 20)
            self.assertNotIn("bogus", saved)
            self.assertEqual(state.load_state(home), saved)
            self.assertIn("ui-state.json", [p.name for p in home.iterdir()])
            (home / "ui-state.json").write_text("kaputt", encoding="utf-8")
            self.assertEqual((state.load_state(home)["active_vault"], state.load_state(home)["recent"]), ("", {}))
            s = state.save_state(home, {"active_vault": 5, "recent": {"a": "x", "b": [1, "ok"]}})
            self.assertEqual((s["active_vault"], s["recent"]), ("", {"b": ["ok"]}))

    def test_state_appearance_defaults_and_validation(self):
        with tempfile.TemporaryDirectory() as t:
            home = Path(t)
            default = {"theme": "system", "figure": "brain", "glow": "orange", "style": "nebula", "motion": True,
                       "counts": False, "random": False, "reading": "medium", "hidden": [],
                       "stars": "normal", "shooting": True, "today": True, "satellites": True, "shape": "ring"}
            self.assertEqual(state.load_state(home)["appearance"], default)
            good = {"theme": "dark", "figure": "core", "glow": "blue", "style": "stars", "motion": False,
                    "counts": True, "random": True, "reading": "large", "hidden": ["orphans", "tasks"],
                    "stars": "many", "shooting": False, "today": False, "satellites": False, "shape": "brain"}
            self.assertEqual(state.save_state(home, {"appearance": good})["appearance"], good)
            self.assertEqual(state.load_state(home)["appearance"], good)
            bad = {"theme": "lila", "figure": "<script>", "glow": 3, "style": None, "motion": "ja", "counts": 1, "random": "ja", "reading": "riesig", "hidden": "tasks", "x": 1}
            self.assertEqual(state.save_state(home, {"appearance": bad})["appearance"], default)
            self.assertEqual(state.save_state(home, {"appearance": "kaputt"})["appearance"], default)
            part = state.save_state(home, {"appearance": {"theme": "light"}})["appearance"]
            self.assertEqual(part, dict(default, theme="light"))
            for fig in ("ship", "brain", "reaper", "core", "custom"):
                self.assertEqual(state.save_state(home, {"appearance": {"figure": fig}})["appearance"]["figure"], fig)

    def test_state_hidden_sidebar_buttons(self):
        with tempfile.TemporaryDirectory() as t:
            home = Path(t)
            a = state.save_state(home, {"appearance": {"hidden": ["tasks", "<x>", "tasks", 3, "backups"]}})["appearance"]
            self.assertEqual(a["hidden"], ["backups", "tasks"])  # nur bekannte Knöpfe, sortiert, ohne Doppelte

    def test_state_profile_clean(self):
        with tempfile.TemporaryDirectory() as t:
            home = Path(t)
            self.assertEqual(state.load_state(home)["profile"], {"name": "", "avatar": False})
            s = state.save_state(home, {"profile": {"name": "  Sven  ", "avatar": True, "x": 1}})
            self.assertEqual(s["profile"], {"name": "Sven", "avatar": True})
            s = state.save_state(home, {"profile": {"name": "x" * 200, "avatar": "ja"}})
            self.assertEqual((len(s["profile"]["name"]), s["profile"]["avatar"]), (state.PROFILE_NAME_MAX, False))
            self.assertEqual(state.save_state(home, {"profile": 5})["profile"], {"name": "", "avatar": False})
            self.assertEqual(state.save_state(home, {"profile": {"name": "a\nb"}})["profile"]["name"], "a b")

    def test_state_open_folders_clean(self):
        with tempfile.TemporaryDirectory() as t:
            home = Path(t) / "home"
            root = Path(t) / "T"
            root.mkdir()
            vid = config.add_vault(home, root).id
            s = state.save_state(home, {"open_folders": {vid: ["a", "a", 3, "a/b", ""], "weg": ["x"]}})
            self.assertEqual(s["open_folders"], {vid: ["a", "a/b"]})
            s = state.save_state(home, {"open_folders": {vid: [f"o{i}" for i in range(5000)]}})
            self.assertEqual(len(s["open_folders"][vid]), state.MAX_OPEN_FOLDERS)
            self.assertEqual(state.save_state(home, {"open_folders": "kaputt"})["open_folders"], {})
            self.assertEqual(state.load_state(home)["open_folders"], {})

    def test_state_favorites_clean(self):
        with tempfile.TemporaryDirectory() as t:
            home = Path(t) / "home"
            root = Path(t) / "T"
            root.mkdir()
            vid = config.add_vault(home, root).id
            s = state.save_state(home, {"favorites": {vid: ["a", "a", 3, "b", ""], "weg": ["x"], 5: ["y"]}})
            self.assertEqual(s["favorites"], {vid: ["a", "b"]})
            s = state.save_state(home, {"favorites": {vid: [f"n{i}" for i in range(900)]}})
            self.assertEqual(len(s["favorites"][vid]), state.MAX_FAVORITES)
            self.assertEqual(state.save_state(home, {"favorites": "kaputt"})["favorites"], {})

    def test_state_overview_mode(self):
        with tempfile.TemporaryDirectory() as t:
            home = Path(t)
            self.assertEqual(state.load_state(home)["overview_mode"], "cloud")
            for mode in ("layers", "cloud", "list"):
                self.assertEqual(state.save_state(home, {"overview_mode": mode})["overview_mode"], mode)
            self.assertEqual(state.load_state(home)["overview_mode"], "list")
            self.assertEqual(state.save_state(home, {"overview_mode": "gitter"})["overview_mode"], "cloud")
            self.assertEqual(set(state.load_state(home)),
                             {"active_vault", "recent", "favorites", "trash_marks", "open_folders", "care_hidden", "appearance", "overview_mode",
                              "profile"})

    def test_state_drops_unknown_vaults_and_caps(self):
        with tempfile.TemporaryDirectory() as t, tempfile.TemporaryDirectory() as v:
            home = Path(t)
            ids = [config.add_vault(home, make_vault(Path(v) / f"t{i:02d}", {"x.md": "x"})).id for i in range(55)]
            recent = {vid: ["x"] for vid in ids}
            recent["weg"] = ["x"]
            s = state.save_state(home, {"active_vault": ids[0], "recent": recent})
            self.assertNotIn("weg", s["recent"])
            self.assertEqual(len(s["recent"]), state.MAX_VAULTS)
            self.assertTrue(set(s["recent"]) <= set(ids))
            config.remove_vault(home, ids[0])
            self.assertNotIn(ids[0], state.load_state(home)["recent"])


if __name__ == "__main__":
    unittest.main()


@unittest.skipUnless(fts5_available(), "SQLite ohne FTS5")
class PdfSearchTests(unittest.TestCase):
    def setUp(self):
        from thebrain import pdftext
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        base = Path(self.tmp.name)
        self.home = base / "home"
        self.root = make_vault(base / "T", {"Haus.md": "# Haus\nLeuchtturm im Text", "Akten/Brief.pdf": b"%PDF"})
        self.vid = api.add_vault(self.home, str(self.root), catalog=False)["id"]
        pages = {"Akten/Brief.pdf": ["Erste Seite", "Der Leuchtturm steht am Meer"]}
        pdftext.update(self.home, self.vid, self.root, ["Akten/Brief.pdf"],
                       lambda p: pages[Path(p).relative_to(self.root).as_posix()])

    def test_search_finds_pdf_page(self):
        hits = api.search_view(self.home, self.vid, "leuchtturm")
        self.assertEqual([h["kind"] for h in hits], ["note", "pdf"])
        pdf = hits[1]
        self.assertEqual((pdf["path"], pdf["page"], pdf["title"], pdf["folder"]), ("Akten/Brief.pdf", 2, "Brief.pdf", "Akten"))
        self.assertIn("<mark>Leuchtturm</mark>", pdf["snippet_html"])
        self.assertEqual(api.search_view(self.home, self.vid, "meer")[0]["kind"], "pdf")

    def test_search_pdf_switch_off(self):
        api.update_vault(self.home, self.vid, {"pdf_search": False})
        self.assertEqual([h["kind"] for h in api.search_view(self.home, self.vid, "leuchtturm")], ["note"])

    def test_search_finds_ocr_page_and_image(self):
        from thebrain import pdftext
        (self.root / "Akten/Scan.pdf").write_bytes(b"%PDF scan")
        (self.root / "Bilder").mkdir()
        (self.root / "Bilder/Tafel.png").write_bytes(b"\x89PNG" + b"0" * (31 * 1024))
        (self.root / "Haus.md").write_text("# Haus\nLeuchtturm im Text\n![[Tafel.png]]", encoding="utf-8")
        api.reindex(self.home, self.vid, force=True)

        def runner(path, mode="pdf"):
            name = Path(path).name
            if mode == "image":
                return "Kreidetafel mit Gezeitenplan"
            pages = {"Brief.pdf": ["Erste Seite", "Der Leuchtturm steht am Meer"], "Scan.pdf": [""]}[name]
            if mode == "ocr":  # wie die Hülle: nur leere Seiten erkennen
                if name == "Brief.pdf":
                    return {"pages": ["Erste Seite (erkannt)", pages[1]], "ocr": [1]}
                return {"pages": ["Gezeiten im Scan"], "ocr": [1]}
            return pages
        pdftext.update(self.home, self.vid, self.root, ["Akten/Brief.pdf", "Akten/Scan.pdf"], runner,
                       ocr=True, image_paths=["Bilder/Tafel.png"])
        hits = api.search_view(self.home, self.vid, "gezeiten")
        kinds = {h["kind"]: h for h in hits}
        self.assertEqual(set(kinds), {"pdf", "image"})
        self.assertTrue(kinds["pdf"]["ocr"])
        self.assertEqual((kinds["image"]["path"], kinds["image"]["title"], kinds["image"]["note"]),
                         ("Bilder/Tafel.png", "Tafel.png", "Haus"))
        self.assertFalse(api.search_view(self.home, self.vid, "meer")[0]["ocr"])  # Textebene, nicht erkannt
        api.update_vault(self.home, self.vid, {"ocr": False})
        self.assertNotIn("image", [h["kind"] for h in api.search_view(self.home, self.vid, "gezeiten")])

    def test_search_without_pdfs_unchanged(self):
        (self.root / "Akten/Brief.pdf").unlink()
        api.reindex(self.home, self.vid, force=True)
        hits = api.search_view(self.home, self.vid, "leuchtturm")
        self.assertEqual([h["kind"] for h in hits], ["note"])  # verschwundene PDF: kein Treffer mehr
        self.assertEqual(set(hits[0]), {"kind", "id", "title", "folder", "snippet_html"})


@unittest.skipUnless(fts5_available(), "SQLite ohne FTS5")
class SmallFeatureTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        base = Path(self.tmp.name)
        self.home = base / "home"
        self.root = make_vault(base / "T", {"Posteingang/a.md": "# A", "Posteingang/sub/b.md": "# B", "c.md": "# C"})
        self.vid = api.add_vault(self.home, str(self.root), catalog=False)["id"]

    def test_daily_with_fixed_date(self):
        from datetime import datetime
        r = api.daily_note(self.home, self.vid, now=datetime(2030, 4, 5, 23, 59))
        self.assertEqual(r, {"id": "Posteingang/2030-04-05", "created": True})
        self.assertEqual((self.root / "Posteingang/2030-04-05.md").read_text(encoding="utf-8"), "# 2030-04-05\n\n")
        api.note_view(self.home, self.vid, r["id"])  # gleich lesbar (eingelesen)

    def test_daily_creates_once(self):
        from datetime import datetime
        now = datetime(2030, 4, 5)
        api.daily_note(self.home, self.vid, now=now)
        (self.root / "Posteingang/2030-04-05.md").write_text("eigener Text", encoding="utf-8")
        r = api.daily_note(self.home, self.vid, now=now)
        self.assertEqual(r, {"id": "Posteingang/2030-04-05", "created": False})
        self.assertEqual((self.root / "Posteingang/2030-04-05.md").read_text(encoding="utf-8"), "eigener Text")
        api.update_vault(self.home, self.vid, {"daily_dir": "Journal/Tage"})
        r = api.daily_note(self.home, self.vid, now=now)
        self.assertEqual(r["id"], "Journal/Tage/2030-04-05")

    def test_daily_uses_template(self):
        from datetime import datetime
        make_vault(self.root, {"Vorlagen/Tagesnotiz.md": "---\ntags: [tag]\n---\n# {{datum}}\nHeute ist {{datum}}.\n"})
        api.daily_note(self.home, self.vid, now=datetime(2030, 4, 5))
        self.assertEqual((self.root / "Posteingang/2030-04-05.md").read_text(encoding="utf-8"),
                         "---\ntags: [tag]\n---\n# 2030-04-05\nHeute ist 2030-04-05.\n")

    def test_inbox_count(self):
        self.assertEqual(api.tree_view(self.home, self.vid)["inbox_count"], 2)
        api.update_vault(self.home, self.vid, {"inbox_dir": "Fehlt"})
        self.assertEqual(api.tree_view(self.home, self.vid)["inbox_count"], 0)


@unittest.skipUnless(fts5_available(), "SQLite ohne FTS5")
class SmallFeatureTests2(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        base = Path(self.tmp.name)
        self.home = base / "home"
        self.root = make_vault(base / "T", {
            "a.md": "---\ntitel: Aufgaben A\n---\n# A\n- [ ] eins\n- [x] fertig\n- [ ] zwei\n",
            "b/c.md": "```\n- [ ] Code\n```\n* [ ] drei",
            "leer.md": "nichts",
            "lang.md": "---\ntags: [x]\nquelle: geheim\n---\n# Überschrift\n\nText mit **fett**, [[Ziel|Alias]], "
                       "[Link](http://x) und `Code`. ![[bild.png]]\n\n- Punkt\n" + "Wort " * 200,
        })
        for i, name in enumerate(("a.md", "b/c.md", "leer.md", "lang.md")):
            t = 1_000_000 + i * 86_400  # feste Zeiten: a ältest, lang neuest
            os.utime(self.root / name, (t, t))
        self.vid = api.add_vault(self.home, str(self.root), catalog=False)["id"]

    def test_tasks_view(self):
        v = api.tasks_view(self.home, self.vid)
        self.assertEqual(v["count"], 3)
        self.assertEqual([g["id"] for g in v["groups"]], ["a", "b/c"])
        self.assertEqual(v["groups"][0]["title"], "Aufgaben A")
        self.assertEqual(v["groups"][0]["tasks"], [{"line": 5, "text": "eins"}, {"line": 7, "text": "zwei"}])
        self.assertEqual(v["groups"][1]["tasks"], [{"line": 4, "text": "drei"}])

    def test_task_done_backs_up_first(self):
        from thebrain import backup
        before = (self.root / "a.md").read_bytes()
        g = api.tasks_view(self.home, self.vid)["groups"][0]
        self.assertEqual(g["fp"], vaultwrite.fingerprint(self.root / "a.md"))
        n = api.note_view(self.home, self.vid, "a")
        self.assertEqual(n["tasks"], [[5, "eins"], [7, "zwei"]])
        res = api.task_done(self.home, self.vid, {"id": "a", "line": 7, "text": "zwei", "fp": g["fp"]})
        self.assertEqual((self.root / "a.md").read_bytes(), before.replace(b"- [ ] zwei", b"- [x] zwei"))
        self.assertEqual(res["fp"], vaultwrite.fingerprint(self.root / "a.md"))
        bs = backup.list_backups(self.home, self.vid)
        self.assertEqual(len(bs), 1)
        self.assertTrue(bs[0]["single"])
        saved = backup.backup_dir(self.home, self.vid, bs[0]["id"]) / "dateien" / "a.md"
        self.assertEqual(saved.read_bytes(), before)
        self.assertEqual(api.tasks_view(self.home, self.vid)["groups"][0]["tasks"], [{"line": 5, "text": "eins"}])
        # alter Fingerabdruck: 409, keine weitere Sicherung, nichts geschrieben
        with self.assertRaises(api.ApiError) as cm:
            api.task_done(self.home, self.vid, {"id": "a", "line": 5, "text": "eins", "fp": g["fp"]})
        self.assertEqual(cm.exception.status, 409)
        self.assertEqual(len(backup.list_backups(self.home, self.vid)), 1)
        for bad in (None, {"id": "a", "line": 5, "text": "eins"}, {"id": "a", "line": "5", "text": "eins", "fp": "x"}):
            with self.assertRaises(api.ApiError) as cm:
                api.task_done(self.home, self.vid, bad)
            self.assertEqual(cm.exception.status, 400)

    def test_task_open_backs_up_first(self):
        from thebrain import backup
        before = (self.root / "a.md").read_bytes()
        v = api.tasks_view(self.home, self.vid, done=True)
        self.assertEqual((v["count"], v["done"]), (1, True))
        g = v["groups"][0]
        self.assertEqual(g["tasks"], [{"line": 6, "text": "fertig"}])
        res = api.task_open(self.home, self.vid, {"id": "a", "line": 6, "text": "fertig", "fp": g["fp"]})
        self.assertEqual((self.root / "a.md").read_bytes(), before.replace(b"- [x] fertig", b"- [ ] fertig"))
        bs = backup.list_backups(self.home, self.vid)
        self.assertEqual(len(bs), 1)
        self.assertEqual(bs[0]["reason"], "vor Aufgabe wieder öffnen")
        saved = backup.backup_dir(self.home, self.vid, bs[0]["id"]) / "dateien" / "a.md"
        self.assertEqual(saved.read_bytes(), before)
        self.assertEqual(res["backup"], bs[0]["id"])
        self.assertEqual(api.tasks_view(self.home, self.vid, done=True)["count"], 0)
        self.assertEqual(api.tasks_view(self.home, self.vid)["count"], 4)
        with self.assertRaises(api.ApiError) as cm:
            api.task_open(self.home, self.vid, {"id": "a", "line": 6, "text": "fertig", "fp": res["fp"]})
        self.assertEqual(cm.exception.status, 409)
        self.assertEqual(len(backup.list_backups(self.home, self.vid)), 1)

    def test_peek_strips_header(self):
        p = api.peek_view(self.home, self.vid, "lang")
        self.assertEqual(p["title"], "Überschrift")
        self.assertNotIn("geheim", p["text"])
        self.assertNotIn("**", p["text"])
        self.assertNotIn("[[", p["text"])
        self.assertNotIn("#", p["text"])
        self.assertTrue(p["text"].startswith("Text mit fett, Alias, Link und Code."), p["text"])
        self.assertLessEqual(len(p["text"]), 301)
        self.assertTrue(p["text"].endswith("…"))
        with self.assertRaises(api.ApiError):
            api.peek_view(self.home, self.vid, "gibtsnicht")

    def test_recent_days_with_fixed_now(self):
        now = 1_000_000 + 3 * 86_400 + 10  # „lang“ gerade eben, „leer“ vor einem Tag
        r = api.recent_view(self.home, self.vid, "1", now=now)
        self.assertEqual([n["id"] for n in r["notes"]], ["lang"])
        r = api.recent_view(self.home, self.vid, "7", now=now)
        self.assertEqual([n["id"] for n in r["notes"]], ["lang", "leer", "b/c", "a"])
        self.assertEqual(r["days"], 7)
        self.assertEqual(r["notes"][0]["mtime"], 1_000_000 + 3 * 86_400)
        self.assertEqual(api.recent_view(self.home, self.vid, "unsinn", now=now)["days"], 7)
        self.assertEqual(api.recent_view(self.home, self.vid, "30", now=now)["days"], 30)


@unittest.skipUnless(fts5_available(), "SQLite ohne FTS5")
class SuggestTargetTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.home = Path(self.tmp.name) / "home"
        self.root = make_vault(Path(self.tmp.name) / "Tresor", {
            "Posteingang/Notiz.md": "---\nquelle: x\n---\n# Zaunlatten\n\nDie Zaunlatten für den Gartenzaun sind bestellt.\n",
            "Posteingang/Andere.md": "# Zaunlatten auch\nZaunlatten Gartenzaun noch einmal.\n",
            "Posteingang/Leer.md": "",
            "wiki/Garten.md": "# Garten\nDer Gartenzaun bekommt neue Zaunlatten.\n",
            "wiki/Zaun.md": "# Zaun\nGartenzaun streichen.\n",
            "wiki/Haus.md": "# Haus\nDas Dach ist neu.\n",
        })
        self.vid = api.add_vault(self.home, str(self.root), catalog=False)["id"]
        api.reindex(self.home, self.vid, force=True)

    def test_suggest_target_excludes_inbox(self):
        res = api.suggest_target(self.home, self.vid, "Posteingang/Notiz")
        self.assertTrue(res["inbox"])
        ids = [n["id"] for n in res["notes"]]
        self.assertEqual(ids[0], "wiki/Garten")
        self.assertIn("wiki/Zaun", ids)
        self.assertNotIn("wiki/Haus", ids)
        self.assertFalse(any(i.startswith("Posteingang/") for i in ids))
        self.assertLessEqual(len(ids), 3)
        self.assertEqual(res["text"], "# Zaunlatten\n\nDie Zaunlatten für den Gartenzaun sind bestellt.")
        self.assertNotIn("quelle", res["text"])
        # außerhalb des Posteingangs gibt es keine Vorschläge
        self.assertEqual(api.suggest_target(self.home, self.vid, "wiki/Garten")["notes"], [])

    def test_suggest_target_empty_note(self):
        res = api.suggest_target(self.home, self.vid, "Posteingang/Leer")
        self.assertEqual((res["inbox"], res["notes"], res["text"]), (True, [], ""))
        with self.assertRaises(api.ApiError):
            api.suggest_target(self.home, self.vid, "Posteingang/Fehlt")
