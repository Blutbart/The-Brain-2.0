import json
import tempfile
import unittest
from datetime import timedelta
from pathlib import Path

from tests.helpers import make_vault
from tests.test_claude_code import FakeEnv, make_fake
from tests.test_entry import Clock
from tests.test_runs import RunTests
from tests.test_store import fts5_available
from thebrain import api, backup, comments, entry, revise, runs, settings
from thebrain import vaultwrite as vw

NOTE = ("---\ntitel: Haus\naktualisiert: 2029-01-01\n---\n# Haus\n\nDas Haus hat drei Zimmer.\n\n"
        "## Zustand\nDer Zustand „Klassifiziert“ gilt weiter.\nSiehe [[Garten]].\n")


def ch(a, b, t):
    return {"von_zeile": a, "bis_zeile": b, "text": t}


class ApplyChangesTests(unittest.TestCase):
    def test_apply_changes_replace_insert_delete(self):
        raw = NOTE.encode("utf-8")
        new = revise.apply_changes(raw, [ch(7, 7, "Das Haus hat vier Zimmer."), ch(10, 9, "Neu eingefügt."),
                                         ch(11, 11, "")]).decode("utf-8")
        lines = new.split("\n")
        self.assertEqual(lines[6], "Das Haus hat vier Zimmer.")
        self.assertEqual(lines[9:11], ["Neu eingefügt.", "Der Zustand „Klassifiziert“ gilt weiter."])
        self.assertNotIn("[[Garten]]", new)
        self.assertTrue(new.startswith("---\ntitel: Haus\naktualisiert: 2029-01-01\n---\n"))
        # Kopf-Feld ändern ist erlaubt, ans Ende anhängen auch
        new = revise.apply_changes(raw, [ch(3, 3, "aktualisiert: 2030-01-02"), ch(12, 11, "Ende.")]).decode("utf-8")
        self.assertIn("aktualisiert: 2030-01-02\n---\n", new)
        self.assertTrue(new.endswith("Siehe [[Garten]].\nEnde.\n"))

    def test_apply_changes_bottom_up_keeps_crlf_bom(self):
        raw = b"\xef\xbb\xbf" + NOTE.replace("\n", "\r\n").encode("utf-8")
        new = revise.apply_changes(raw, [ch(5, 5, "# Haus am See"), ch(7, 7, "Zeile A\nZeile B"), ch(11, 11, "Ende")])
        self.assertTrue(new.startswith(b"\xef\xbb\xbf---\r\n"))
        text = new[3:].decode("utf-8")
        self.assertNotIn("\n", text.replace("\r\n", ""))
        self.assertIn("# Haus am See\r\n\r\nZeile A\r\nZeile B\r\n", text)
        self.assertTrue(text.endswith("Ende\r\n"))
        no_end = b"# A\nalt"
        self.assertEqual(revise.apply_changes(no_end, [ch(2, 2, "neu")]), b"# A\nneu")

    def test_apply_changes_rejects_overlap_range_count(self):
        raw = NOTE.encode("utf-8")
        bad = [
            [],
            [ch(7, 8, "x"), ch(8, 9, "y")],             # überschneidet sich
            [ch(7, 9, "x"), ch(9, 8, "y")],             # Einfügung mitten in einer Ersetzung
            [ch(10, 9, "a"), ch(10, 9, "b")],           # zwei Einfügungen an derselben Stelle
            [ch(0, 1, "x")], [ch(5, 40, "x")], [ch(14, 13, "x")], [ch(7, 5, "x")],
            [ch(7, 7, "x")] * 11,
            [{"von_zeile": True, "bis_zeile": 1, "text": "x"}], [{"von_zeile": 1}], ["x"],
            [ch(7, 6, "  ")],                           # leere Einfügung
            [ch(7, 7, "x" * (revise.CHANGE_TEXT_MAX + 1))],
        ]
        for changes in bad:
            with self.assertRaises(revise.RevisionError, msg=repr(changes)[:80]):
                revise.apply_changes(raw, changes)
        ok = revise.apply_changes(raw, [ch(7, 7, "x"), ch(8, 7, "davor"), ch(9, 9, "y")])  # angrenzend ist erlaubt
        self.assertIn(b"x\ndavor\n\ny\n", ok)

    def test_apply_changes_keeps_header_fences(self):
        raw = NOTE.encode("utf-8")
        for changes in ([ch(1, 1, "titel: x")], [ch(4, 4, "x")], [ch(3, 5, "x")], [ch(1, 0, "vor dem Kopf")],
                        [ch(2, 2, "titel: x\n---\nmehr")], [ch(3, 2, "...")]):
            with self.assertRaises(revise.RevisionError, msg=repr(changes)):
                revise.apply_changes(raw, changes)
        with self.assertRaises(revise.RevisionError):  # ohne Kopf keinen anlegen
            revise.apply_changes(b"# A\ntext\n", [ch(1, 0, "---\ntitel: x\n---")])
        self.assertEqual(revise.apply_changes(b"# A\ntext\n", [ch(2, 2, "---")]), b"# A\n---\n")


@unittest.skipUnless(fts5_available(), "SQLite ohne FTS5")
class ReviseApiTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        base = Path(self.tmp.name)
        self.home = base / "home"
        self.root = make_vault(base / "Tresor", {"wiki/Haus.md": NOTE, "wiki/Garten.md": "# Garten\n",
                                                  "CLAUDE.md": "Tresor-Regel"})
        self.vid = api.add_vault(self.home, str(self.root), catalog=False)["id"]
        api.reindex(self.home, self.vid, force=True)
        self.claude = make_fake(base)
        settings.save(self.home, {"claude_path": self.claude})
        self.log = base / "log.jsonl"
        self.clock = Clock()
        self.file = self.root / "wiki/Haus.md"
        FakeEnv(self, FAKE_CLAUDE_LOG=str(self.log), FAKE_CLAUDE_MODE="json")
        entry._proposals.clear()
        self.k1 = self.comment("drei Zimmer", 7, "Es sind vier Zimmer.")
        self.k2 = self.comment("Klassifiziert", 10, "Zustand entfällt laut Folie.")

    def comment(self, quote, line, text):
        fp = comments.load(self.root, "Kommentare", "wiki/Haus.md")[1]
        r = comments.add(self.root, "Kommentare", "wiki/Haus.md", NOTE, quote, line, None, text, self.clock(), fp)
        return r["comment"]["id"]

    def answer(self, obj):
        FakeEnv(self, FAKE_CLAUDE_OUTPUT=json.dumps(obj))

    def propose(self, ids=None, **kw):
        body = {"note": "wiki/Haus", "ids": ids if ids is not None else [self.k1, self.k2]}
        body.update(kw)
        return api.revise_propose(self.home, self.vid, body, clock=self.clock)

    def status_of(self):
        return {c["id"]: c["status"] for c in comments.list_for(self.root, "Kommentare", "wiki/Haus.md", NOTE)["comments"]}

    def test_propose_with_fake_claude(self):
        self.answer({"aenderungen": [ch(7, 7, "Das Haus hat vier Zimmer.")], "erledigt": [self.k1],
                     "nicht_umgesetzt": [{"id": self.k2, "grund": "Folie fehlt."}], "hinweis": "Zimmer korrigiert."})
        before = self.file.read_bytes()
        r = self.propose(extra="Bitte knapp.")
        self.assertEqual(self.file.read_bytes(), before)  # noch nichts geschrieben
        self.assertIn(["+", "Das Haus hat vier Zimmer.", [[13, 17]]], r["diff"])
        self.assertIn(["-", "Das Haus hat drei Zimmer.", [[13, 17]]], r["diff"])
        self.assertEqual((r["erledigt"], r["nicht_umgesetzt"][0]["grund"]), ([self.k1], "Folie fehlt."))
        call = json.loads(self.log.read_text().splitlines()[0])
        for part in ("Tresor-Regel", self.k1, "> drei Zimmer", "Es sind vier Zimmer.", "Bitte knapp.", "- Garten",
                     "   7| Das Haus hat drei Zimmer."):
            self.assertIn(part, call["stdin"])
        argv = call["argv"]
        self.assertEqual(argv[argv.index("--tools") + 1], "")
        self.assertIn("aenderungen", argv[argv.index("--json-schema") + 1])
        self.assertTrue(call["cwd"].endswith("wiki"))

    def test_propose_bad_json_no_change(self):
        before = self.file.read_bytes()
        for out in ({"aenderungen": [ch(1, 1, "x")], "erledigt": [], "nicht_umgesetzt": [], "hinweis": ""},
                    {"aenderungen": [ch(7, 99, "x")], "erledigt": [], "nicht_umgesetzt": [], "hinweis": ""},
                    {"aenderungen": "x", "erledigt": [], "nicht_umgesetzt": [], "hinweis": ""}):
            self.answer(out)
            with self.assertRaises(api.ApiError) as cm:
                self.propose()
            self.assertEqual(cm.exception.status, 422)
        FakeEnv(self, FAKE_CLAUDE_MODE="garbage")
        with self.assertRaises(api.ApiError) as cm:
            self.propose()
        self.assertEqual(cm.exception.status, 502)
        self.assertEqual(self.file.read_bytes(), before)
        self.assertEqual(entry._proposals, {})
        self.assertEqual(set(self.status_of().values()), {"offen"})

    def test_nothing_changed_returns_reasons(self):
        self.answer({"aenderungen": [], "erledigt": [], "nicht_umgesetzt": [{"id": self.k1, "grund": "unklar"}],
                     "hinweis": "Nichts zu tun."})
        r = self.propose()
        self.assertEqual((r["id"], r["diff"], r["nicht_umgesetzt"][0]["id"]), (None, [], self.k1))

    def test_accept_backs_up_then_marks_done(self):
        self.answer({"aenderungen": [ch(7, 7, "Das Haus hat vier Zimmer.")], "erledigt": [self.k1, "k-ffff"],
                     "nicht_umgesetzt": [], "hinweis": ""})
        r = self.propose()
        self.assertEqual(r["erledigt"], [self.k1])  # unbekannte Kennung fällt weg
        res = api.revise_accept(self.home, self.vid, {"id": r["id"], "expected": r["expected"]}, clock=self.clock)
        self.assertIn(b"vier Zimmer", self.file.read_bytes())
        b = backup.info(self.home, self.vid, res["backup"])
        self.assertEqual(b["reason"], "vor Kommentar umsetzen")
        saved = backup.backup_dir(self.home, self.vid, res["backup"]) / "dateien" / "wiki" / "Haus.md"
        self.assertEqual(saved.read_bytes(), NOTE.encode("utf-8"))
        self.assertEqual(res["done"], [self.k1])
        self.assertEqual(self.status_of(), {self.k1: "erledigt", self.k2: "offen"})

    def test_accept_conflict_nothing_written(self):
        self.answer({"aenderungen": [ch(7, 7, "neu")], "erledigt": [self.k1], "nicht_umgesetzt": [], "hinweis": ""})
        r = self.propose()
        self.file.write_text(NOTE + "von Hand\n", encoding="utf-8")
        with self.assertRaises(api.ApiError) as cm:
            api.revise_accept(self.home, self.vid, {"id": r["id"], "expected": r["expected"]}, clock=self.clock)
        self.assertEqual(cm.exception.status, 409)
        self.assertEqual(self.file.read_text(encoding="utf-8"), NOTE + "von Hand\n")
        self.assertEqual(backup.list_backups(self.home, self.vid), [])
        self.assertEqual(self.status_of()[self.k1], "offen")

    def test_accept_expired_fixed_clock(self):
        self.answer({"aenderungen": [ch(7, 7, "neu")], "erledigt": [self.k1], "nicht_umgesetzt": [], "hinweis": ""})
        r = self.propose()
        later = Clock(self.clock.t + timedelta(seconds=entry.PROPOSAL_TTL + 1))
        with self.assertRaises(api.ApiError) as cm:
            api.revise_accept(self.home, self.vid, {"id": r["id"], "expected": r["expected"]}, clock=later)
        self.assertEqual(cm.exception.status, 410)
        self.assertEqual(self.file.read_text(encoding="utf-8"), NOTE)

    def test_unknown_comment_ids_ignored(self):
        with self.assertRaises(api.ApiError) as cm:
            self.propose(ids=["k-ffff", "kaputt"])
        self.assertEqual(cm.exception.status, 422)
        comments.set_status(self.root, "Kommentare", "wiki/Haus.md", self.k2, "erledigt", self.clock(),
                            comments.load(self.root, "Kommentare", "wiki/Haus.md")[1])
        self.answer({"aenderungen": [ch(7, 7, "neu")], "erledigt": [self.k1, self.k2], "nicht_umgesetzt": [],
                     "hinweis": ""})
        r = self.propose(ids=[self.k1, self.k2, "k-ffff"])
        self.assertEqual((r["comments"], r["erledigt"]), ([self.k1], [self.k1]))  # erledigte zählen nicht

    def test_handoff_prompt_contains_comments(self):
        r = api.revise_handoff(self.home, self.vid, {"note": "wiki/Haus", "ids": [self.k1], "preview": True})
        self.assertIn("„wiki/Haus.md“", r["prompt"])
        self.assertIn(self.k1, r["prompt"])
        self.assertIn("> drei Zimmer", r["prompt"])
        self.assertIn("Es sind vier Zimmer.", r["prompt"])
        self.assertIn("auch in anderen", r["prompt"])
        self.assertNotIn(self.k2, r["prompt"])
        self.assertEqual(r["ids"], [self.k1])


@unittest.skipUnless(fts5_available(), "SQLite ohne FTS5")
class ReviseRunTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        base = Path(self.tmp.name)
        self.home = base / "home"
        self.root = make_vault(base / "Tresor", {"wiki/Haus.md": NOTE})
        self.vid = api.add_vault(self.home, str(self.root), catalog=False)["id"]
        api.reindex(self.home, self.vid, force=True)
        self.claude = make_fake(base)
        settings.save(self.home, {"claude_path": self.claude})
        self.clock = Clock()
        FakeEnv(self, FAKE_CLAUDE_LOG=str(base / "log.jsonl"), FAKE_CLAUDE_MODE="stream")
        runs._runs.clear()
        runs._active = None
        self.addCleanup(RunTests._stop, self)
        r = comments.add(self.root, "Kommentare", "wiki/Haus.md", NOTE, "drei Zimmer", 7, None, "vier", self.clock(), "")
        self.kid = r["comment"]["id"]

    def test_runs_comments_done_only_on_click(self):
        res = api.revise_handoff(self.home, self.vid, {"note": "wiki/Haus", "ids": [self.kid]}, clock=self.clock)
        runs.wait(res["run"], 20)
        st = api.run_status(self.home, res["run"], "0")
        self.assertEqual(st["status"], "done")
        self.assertEqual(st["meta"]["comments"], {"note": "wiki/Haus.md", "ids": [self.kid], "done": False})
        self.assertEqual(len(backup.list_backups(self.home, self.vid)), 1)  # Sicherung vorher
        status = lambda: comments.list_for(self.root, "Kommentare", "wiki/Haus.md", NOTE)["comments"][0]["status"]
        self.assertEqual(status(), "offen")  # nicht automatisch
        self.assertEqual(api.run_comments_done(self.home, res["run"], clock=self.clock)["done"], [self.kid])
        self.assertEqual(status(), "erledigt")
        self.assertTrue(api.run_status(self.home, res["run"], "0")["meta"]["comments"]["done"])
        self.assertEqual(api.run_comments_done(self.home, res["run"], clock=self.clock)["done"], [])
        runs._runs.clear()  # nach einem Neustart aus der gespeicherten Zusammenfassung
        self.assertTrue(api.run_status(self.home, res["run"], "0")["meta"]["comments"]["done"])


if __name__ == "__main__":
    unittest.main()
