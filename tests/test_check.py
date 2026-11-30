import json
import os
import stat
import tempfile
import threading
import unittest
from datetime import datetime, timedelta
from pathlib import Path

from tests.helpers import make_vault
from tests.test_store import fts5_available
from tests.test_claude_code import FakeEnv, make_fake
from tests.test_server import TOKEN, Client
from thebrain import api, check, comments, settings
from thebrain.server import make_server
from thebrain.note import parse_note
from thebrain.store import build_store

NOW = datetime(2030, 3, 4, 10, 0)  # fest, nie die echte Uhr

HAUS = "---\ntitel: Haus\n---\n# Haus\n\nDas Haus hat drei Zimmer.\n\n## Garten Zaun\nDer Zaun ist grün.\n"
GARTEN = "# Garten\n\nIm [[Haus]] gibt es vier Zimmer.\n"
ZAUN = "# Zaun Farbe\n\nDer Zaun ist rot gestrichen.\n"
FREMD = "# Fremd\n\nGanz anderes Thema.\n"


class Clock:
    def __init__(self, t=NOW):
        self.t = t

    def __call__(self):
        self.t += timedelta(seconds=1)
        return self.t


def answer(*funde):
    return {"funde": list(funde)}


def fund(qa, path, qb, la=6, lb=3, why="Zahl der Zimmer", sure="hoch"):
    return {"a": {"zeile": la, "zitat": qa}, "b": {"notiz": path, "zeile": lb, "zitat": qb},
            "erklaerung": why, "sicherheit": sure}


@unittest.skipUnless(fts5_available(), "SQLite ohne FTS5")
class CheckTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.home = Path(self.tmp.name) / "home"
        self.home.mkdir()
        self.root = Path(self.tmp.name) / "Tresor"
        self.db = Path(self.tmp.name) / "index.sqlite"
        self.files = {"wiki/Haus.md": HAUS, "wiki/Garten.md": GARTEN, "wiki/Zaun.md": ZAUN, "Fremd.md": FREMD}
        self.build(self.files, edges=[("wiki/Garten", "wiki/Haus")],
                   clusters={"wiki/Haus": "w", "wiki/Garten": "w", "wiki/Zaun": "w", "Fremd": "f"})
        self.clock = Clock()
        self.addCleanup(self._stop)

    def _stop(self):
        c = check.active()
        if c is not None:
            c.cancel_requested = True
            check.wait(5)

    def build(self, files, edges=(), clusters=None, mtimes=None):
        make_vault(self.root, files)
        notes = []
        for i, (path, text) in enumerate(sorted(files.items())):
            n = parse_note(path, text.encode("utf-8"), ["titel"], ["tags"])
            n.mtime = (mtimes or {}).get(path, 1000 + i)
            notes.append(n)
        build_store(self.db, notes, clusters or {n.id: "" for n in notes}, edges)

    def req(self, rel="wiki/Haus.md"):
        return check.prepare(self.root, self.db, rel)

    # --- Auswahl ---
    def test_changed_notes_by_hash(self):
        res = check.changed_notes(self.home, "t", self.root, self.db, 20)
        self.assertEqual(res["total"], 4)
        check.mark_checked(self.home, "t", "wiki/Haus.md", check.body_hash(HAUS))
        res = check.changed_notes(self.home, "t", self.root, self.db, 20)
        self.assertNotIn("wiki/Haus.md", res["notes"])
        # nur der Kopf geändert: zählt nicht als geändert
        make_vault(self.root, {"wiki/Haus.md": HAUS.replace("titel: Haus", "titel: Haus\nneu: ja")})
        self.assertNotIn("wiki/Haus.md", check.changed_notes(self.home, "t", self.root, self.db, 20)["notes"])
        make_vault(self.root, {"wiki/Haus.md": HAUS + "Noch ein Satz.\n"})
        self.assertIn("wiki/Haus.md", check.changed_notes(self.home, "t", self.root, self.db, 20)["notes"])
        # zuletzt geänderte zuerst, Grenze
        self.build(self.files, mtimes={"Fremd.md": 5000, "wiki/Zaun.md": 4000})
        res = check.changed_notes(self.home, "t", self.root, self.db, 2)
        self.assertEqual((res["notes"], res["total"]), (["Fremd.md", "wiki/Zaun.md"], 3))

    def test_partners_links_first_then_cluster(self):
        ps = check.partners(self.db, "wiki/Haus")
        self.assertEqual([(p["id"], p["why"]) for p in ps], [("wiki/Garten", "link"), ("wiki/Zaun", "cluster")])
        self.assertEqual(check.partners(self.db, "wiki/Haus", k=1)[0]["id"], "wiki/Garten")
        self.assertNotIn("Fremd", [p["id"] for p in ps])

    def test_partners_skip_comments_and_plans(self):
        files = dict(self.files)
        files["wiki/Plan.md"] = "---\ntyp: Vorplanung\n---\n# Plan Zaun\nZaun Haus\n"
        files["wiki/Gross.md"] = "# Groß Zaun\n" + "Zaun " * 30_000
        files["Kommentare/wiki/Haus.md"] = "---\ntyp: kommentare\nnotiz: wiki/Haus.md\n---\n## Zaun\n"
        self.build({k: v for k, v in files.items() if not k.startswith("Kommentare/")},
                   edges=[("wiki/Plan", "wiki/Haus"), ("wiki/Gross", "wiki/Haus")],
                   clusters={k[:-3]: "w" for k in files})
        ids = [p["id"] for p in check.partners(self.db, "wiki/Haus")]
        self.assertNotIn("wiki/Plan", ids)
        self.assertNotIn("wiki/Gross", ids)
        self.assertFalse(any(i.startswith("Kommentare/") for i in ids))
        res = check.changed_notes(self.home, "t", self.root, self.db, 50)
        self.assertNotIn("wiki/Plan.md", res["notes"])
        self.assertNotIn("wiki/Gross.md", res["notes"])

    def test_request_size_limit(self):
        big = "# Garten\n\nIm [[Haus]] gibt es vier Zimmer.\n" + ("Ein langer Satz über den Garten. " * 2400)
        files = dict(self.files, **{"wiki/Garten.md": big, "wiki/Haus.md": HAUS + ("Mehr Text zum Haus. " * 3500)})
        self.build(files, edges=[("wiki/Garten", "wiki/Haus")], clusters={"wiki/Haus": "w", "wiki/Garten": "w",
                                                                          "wiki/Zaun": "w", "Fremd": "f"})
        r = self.req()
        body = r["prompt"]
        self.assertLessEqual(len(body), check.REQUEST_MAX + 2000)
        self.assertIn("…(gekürzt)", body)
        self.assertIn("## Partner: wiki/Garten.md", body)

    # --- Beleg-Prüfung ---
    def test_findings_without_quote_dropped(self):
        r = self.req()
        found, dropped, _ = check.parse_answer(answer(
            fund("Das Haus hat drei Zimmer", "wiki/Garten.md", "gibt es vier Zimmer"),
            fund("Das Haus hat fünf Zimmer", "wiki/Garten.md", "gibt es vier Zimmer"),
            fund("drei Zimmer", "wiki/Garten.md", "gibt es zehn Zimmer"),
            fund("", "wiki/Garten.md", "vier Zimmer")), r)
        self.assertEqual((len(found), dropped), (1, 3))
        f = found[0]
        self.assertEqual((f["a"]["line"], f["b"]["line"], f["b"]["title"]), (6, 3, "Garten"))
        with self.assertRaises(check.CheckError):
            check.parse_answer({"x": 1}, r)

    def test_findings_foreign_partner_dropped(self):
        r = self.req()
        found, dropped, _ = check.parse_answer(answer(
            fund("drei Zimmer", "Fremd.md", "anderes Thema"),
            fund("Der Zaun ist grün", "wiki/Zaun", "Der Zaun ist rot")), r)
        self.assertEqual(dropped, 1)
        self.assertEqual([f["b"]["path"] for f in found], ["wiki/Zaun.md"])

    def test_ignored_finding_skipped(self):
        r = self.req()
        key = check.finding_key("wiki/Garten.md", "gibt es  vier **Zimmer**", "wiki/Haus.md", "drei Zimmer")
        found, dropped, hidden = check.parse_answer(answer(
            fund("drei Zimmer", "wiki/Garten.md", "gibt es vier Zimmer"),
            fund("Der Zaun ist grün", "wiki/Zaun.md", "Der Zaun ist rot")), r, {key})
        self.assertEqual((len(found), dropped, hidden), (1, 0, 1))
        self.assertEqual(found[0]["b"]["path"], "wiki/Zaun.md")

    # --- Ablauf ---
    def start(self, rels, ask, keep=check.KEEP):
        return check.start(self.home, "t", self.root, self.db, rels, ask, self.clock, keep=keep)

    def test_one_check_at_a_time(self):
        gate = threading.Event()

        def ask(prompt, schema, system, cwd):
            gate.wait(5)
            return answer(fund("drei Zimmer", "wiki/Garten.md", "vier Zimmer"))
        s = self.start(["wiki/Haus.md", "wiki/Garten.md"], ask)
        self.assertEqual((s["status"], s["total"]), ("running", 2))
        with self.assertRaises(check.CheckError):
            self.start(["wiki/Zaun.md"], ask)
        gate.set()
        check.wait(5)
        res = check.status(self.home, s["id"])
        self.assertEqual((res["status"], res["done"]), ("done", 2))
        self.assertEqual(len(res["findings"]), 1)  # derselbe Fund von beiden Seiten zählt einmal
        self.assertIsNone(check.active())
        # nach dem Prüfen gilt die Notiz nicht mehr als geändert
        self.assertNotIn("wiki/Haus.md", check.changed_notes(self.home, "t", self.root, self.db, 20)["notes"])

    def test_cancel_stops_after_current(self):
        gate, entered, calls = threading.Event(), threading.Event(), []

        def ask(prompt, schema, system, cwd):
            calls.append(1)
            if len(calls) == 1:
                entered.set()
                gate.wait(5)
                return answer()
            raise RuntimeError("kaputt")
        s = self.start(["wiki/Haus.md", "wiki/Garten.md", "wiki/Zaun.md"], ask)
        entered.wait(5)
        self.assertTrue(check.cancel(s["id"]))
        gate.set()
        check.wait(5)
        res = check.status(self.home, s["id"])
        self.assertEqual((res["status"], res["done"], len(calls)), ("cancelled", 1, 1))
        self.assertFalse(check.cancel(s["id"]))

    def test_failed_note_listed_check_continues(self):
        def ask(prompt, schema, system, cwd):
            if "Notiz A: wiki/Haus.md" in prompt:
                raise RuntimeError("Zeitüberschreitung")
            return answer()
        s = self.start(["wiki/Haus.md", "wiki/Garten.md", "Fremd.md"], ask)
        check.wait(5)
        res = check.status(self.home, s["id"])
        self.assertEqual((res["status"], res["done"]), ("done", 3))
        self.assertEqual([f["note"] for f in res["failed"]], ["wiki/Haus.md"])
        self.assertEqual(res["no_partner"], ["Fremd.md"])
        self.assertIn("wiki/Haus.md", check.changed_notes(self.home, "t", self.root, self.db, 20)["notes"])

    def test_report_keep_20_private(self):
        for _ in range(3):
            self.start(["wiki/Haus.md"], lambda *a: answer(), keep=2)
            check.wait(5)
        d = self.home / "pruefungen" / "t"
        files = sorted(d.glob("*.json"))
        self.assertEqual(len(files), 2)
        self.assertEqual(stat.S_IMODE(os.stat(d).st_mode), 0o700)
        self.assertEqual(stat.S_IMODE(os.stat(self.home / "pruefungen").st_mode), 0o700)
        self.assertTrue(all(stat.S_IMODE(os.stat(f).st_mode) == 0o600 for f in files))
        self.assertEqual(len(check.list_reports(self.home, "t")), 2)
        self.assertFalse(any(p.name.endswith(".json") for p in self.root.rglob("*")))  # nichts im Tresor

    def test_to_comment_creates_anchored_comment(self):
        s = self.start(["wiki/Haus.md"], lambda *a: answer(
            fund("drei Zimmer", "wiki/Garten.md", "gibt es vier Zimmer", why="Zimmerzahl widerspricht sich.")))
        check.wait(5)
        before = (self.root / "wiki/Haus.md").read_bytes()
        res = check.to_comment(self.home, "t", self.root, "Kommentare", s["id"], 0, NOW)
        self.assertEqual((self.root / "wiki/Haus.md").read_bytes(), before)
        c = res["comment"]
        self.assertEqual((c["line_from"], c["quote"]), (6, "drei Zimmer"))
        self.assertEqual(c["text"], "Möglicher Widerspruch zu [[wiki/Garten]] (Zeile 3): ‚gibt es vier Zimmer‘. "
                                    "Zimmerzahl widerspricht sich. Bitte prüfen und nach den Regeln des Tresors "
                                    "behandeln.")
        listed = comments.list_for(self.root, "Kommentare", "wiki/Haus.md", HAUS)["comments"]
        self.assertEqual([x["id"] for x in listed], [c["id"]])
        rep = check.status(self.home, s["id"])
        self.assertEqual((rep["findings"][0]["state"], rep["findings"][0]["comment"]), ("uebernommen", c["id"]))
        with self.assertRaises(check.CheckError):
            check.to_comment(self.home, "t", self.root, "Kommentare", s["id"], 0, NOW)
        with self.assertRaises(check.CheckError):
            check.to_comment(self.home, "t", self.root, "Kommentare", s["id"], 5, NOW)

    def test_ignore_and_unignore(self):
        f = fund("drei Zimmer", "wiki/Garten.md", "gibt es vier Zimmer")
        s = self.start(["wiki/Haus.md"], lambda *a: answer(f))
        check.wait(5)
        res = check.ignore(self.home, "t", s["id"], 0, NOW)
        self.assertEqual(check.status(self.home, s["id"])["findings"][0]["state"], "ausgeblendet")
        listed = check.ignored_list(self.home, "t")
        self.assertEqual([(x["key"], x["date"]) for x in listed], [(res["key"], "2030-03-04")])
        s2 = self.start(["wiki/Haus.md"], lambda *a: answer(f))
        check.wait(5)
        rep = check.status(self.home, s2["id"])
        self.assertEqual((rep["findings"], rep["hidden"]), ([], 1))
        self.assertEqual(check.unignore(self.home, "t", res["key"]), {"count": 0})
        with self.assertRaises(check.CheckError):
            check.unignore(self.home, "t", res["key"])

    def test_estimate_api_vs_claude_code(self):
        rels = ["wiki/Haus.md", "Fremd.md"]
        cc = check.estimate(self.root, self.db, rels, "claude_code", "")
        self.assertEqual((cc["notes"], cc["requests"], cc["without_partner"], cc["cost_usd"]), (2, 1, 1, None))
        self.assertEqual(cc["hint"], "Läuft über dein Abo.")
        self.assertGreater(cc["chars"], len(HAUS))
        api = check.estimate(self.root, self.db, rels, "api", "claude-opus-5-5")
        expect = (api["chars"] / 4 * 4.0 + check.OUT_TOKENS * 20.0) / 1_000_000
        self.assertAlmostEqual(api["cost_usd"], round(expect, 4))
        self.assertIsNone(check.estimate(self.root, self.db, rels, "api", "unbekannt")["cost_usd"])


@unittest.skipUnless(fts5_available(), "SQLite ohne FTS5")
class CheckServerTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        base = Path(self.tmp.name)
        self.home = base / "home"
        self.root = make_vault(base / "Tresor", {"wiki/Haus.md": HAUS, "wiki/Garten.md": GARTEN})
        self.vid = api.add_vault(self.home, str(self.root), catalog=False)["id"]
        api.reindex(self.home, self.vid, force=True)
        settings.save(self.home, {"claude_path": make_fake(base)})
        FakeEnv(self, FAKE_CLAUDE_MODE="json", FAKE_CLAUDE_OUTPUT=json.dumps(answer(
            fund("drei Zimmer", "wiki/Garten.md", "gibt es vier Zimmer"))))
        self.server = make_server(self.home, TOKEN, 0, opener=lambda p: None, revealer=lambda p: None)
        threading.Thread(target=self.server.serve_forever, daemon=True).start()
        self.addCleanup(self.server.server_close)
        self.addCleanup(self.server.shutdown)
        self.c = Client(self.server.server_address[1])
        self.addCleanup(check.wait, 10)

    def test_check_endpoints(self):
        before = {p: p.read_bytes() for p in self.root.rglob("*.md")}
        base = f"/api/v/{self.vid}/check"
        st, d = self.c.json("GET", base)
        self.assertEqual((st, d["changed"], d["reports"], d["active"]), (200, 2, [], None))
        st, d = self.c.json("POST", base + "/estimate", {"note": "wiki/Haus"})
        self.assertEqual((st, d["requests"], d["hint"]), (200, 1, "Läuft über dein Abo."))
        st, d = self.c.json("POST", base + "/start", {"note": "wiki/Haus"})
        self.assertEqual((st, d["status"], d["total"]), (200, "running", 1))
        cid = d["id"]
        check.wait(20)
        st, d = self.c.json("GET", "/api/checks/active")
        self.assertEqual((st, d["active"]), (200, None))
        st, d = self.c.json("GET", f"/api/checks/{cid}")
        self.assertEqual((st, d["status"], len(d["findings"])), (200, "done", 1), d)
        self.assertEqual({p: p.read_bytes() for p in self.root.rglob("*.md")}, before)  # Prüfung schreibt nie
        st, d = self.c.json("POST", f"/api/checks/{cid}/finding/0/comment")
        self.assertEqual((st, d["comment"]["line_from"]), (200, 6))
        self.assertTrue((self.root / "Kommentare/wiki/Haus.md").is_file())
        st, d = self.c.json("POST", f"/api/checks/{cid}/finding/0/comment")
        self.assertEqual(st, 409)
        st, d = self.c.json("POST", f"/api/checks/{cid}/finding/7/ignore")
        self.assertEqual(st, 409)
        st, d = self.c.json("POST", f"/api/checks/{cid}/finding/0/ignore")
        self.assertEqual((st, d["count"]), (200, 1))
        key = d["key"]
        st, d = self.c.json("GET", base + "/ignored")
        self.assertEqual([x["key"] for x in d["items"]], [key])
        st, d = self.c.json("DELETE", base + "/ignored?key=" + key)
        self.assertEqual((st, d["count"]), (200, 0))
        st, d = self.c.json("GET", "/api/checks/20300101-000000-abcdef")
        self.assertEqual(st, 404)
        st, d = self.c.json("POST", f"/api/checks/{cid}/cancel")
        self.assertEqual((st, d["ok"]), (200, False))


if __name__ == "__main__":
    unittest.main()
