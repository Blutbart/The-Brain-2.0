import io
import json
import tempfile
import unittest
from datetime import datetime, timedelta
from pathlib import Path

from tests.helpers import make_vault
from tests.test_claude_code import FakeEnv, make_fake
from tests.test_store import fts5_available
from thebrain import api, backup, entry, settings
from thebrain import vaultwrite as vw

NOTE = "---\ntitel: Tag\ntags: [x]\n---\n# Tag\n\n## Notizen\n- eins\n- zwei\n\n## Aufgaben\n- [ ] A\n"


class Clock:
    def __init__(self, t=datetime(2030, 1, 2, 9, 5, 0)):
        self.t = t

    def __call__(self):
        return self.t


def old_lines_kept(old: bytes, new: bytes) -> bool:
    """Alle alten Zeilen stehen unverändert und in derselben Reihenfolge im neuen Text."""
    a = old.splitlines(keepends=True)
    b = new.splitlines(keepends=True)
    j = 0
    for k, line in enumerate(a):
        last = k == len(a) - 1
        while j < len(b) and not (b[j] == line or (last and b[j].rstrip(b"\r\n") == line)):
            j += 1
        if j == len(b):
            return False
        j += 1
    return True


class ApplyTests(unittest.TestCase):
    def test_apply_inserts_keeps_old_lines(self):
        raw = NOTE.encode()
        new = entry.apply_inserts(raw, [{"nach_zeile": 9, "text": "- drei"}])
        self.assertTrue(old_lines_kept(raw, new))
        self.assertIn(b"- zwei\n- drei\n\n## Aufgaben", new)
        self.assertEqual(len(new.splitlines()), len(raw.splitlines()) + 1)
        # mehrzeiliger Text, Ende ohne Zeilenumbruch
        raw2 = b"# A\nletzte Zeile"
        new2 = entry.apply_inserts(raw2, [{"nach_zeile": 2, "text": "\nneu 1\nneu 2\n"}])
        self.assertEqual(new2, b"# A\nletzte Zeile\nneu 1\nneu 2\n")
        self.assertTrue(old_lines_kept(raw2, new2))

    def test_apply_inserts_bottom_up(self):
        raw = NOTE.encode()
        new = entry.apply_inserts(raw, [{"nach_zeile": 12, "text": "- [ ] B"},
                                        {"nach_zeile": 9, "text": "- drei"},
                                        {"nach_zeile": 9, "text": "- vier"}])
        text = new.decode()
        self.assertIn("- zwei\n- drei\n- vier\n", text)
        self.assertTrue(text.endswith("- [ ] A\n- [ ] B\n"))
        self.assertTrue(old_lines_kept(raw, new))
        # 0 = ganz oben, aber nach dem Kopf
        top = entry.apply_inserts(raw, [{"nach_zeile": 0, "text": "Oben"}]).decode()
        self.assertTrue(top.startswith("---\ntitel: Tag\ntags: [x]\n---\nOben\n# Tag"))
        self.assertTrue(entry.apply_inserts(b"# A\n", [{"nach_zeile": 0, "text": "x"}]).startswith(b"x\n# A"))

    def test_apply_inserts_rejects_header_and_range(self):
        raw = NOTE.encode()
        bad = [
            [{"nach_zeile": 2, "text": "in den Kopf"}],
            [{"nach_zeile": 3, "text": "in den Kopf"}],
            [{"nach_zeile": 99, "text": "x"}],
            [{"nach_zeile": -1, "text": "x"}],
            [{"nach_zeile": True, "text": "x"}],
            [{"nach_zeile": "5", "text": "x"}],
            [{"nach_zeile": 5, "text": "   "}],
            [{"nach_zeile": 5, "text": "x" * (entry.INSERT_TEXT_MAX + 1)}],
            [{"nach_zeile": 5, "text": "x"}] * 6,
            [], None, "kein", [5],
        ]
        for b in bad:
            with self.assertRaises(entry.EntryError, msg=repr(b)[:60]):
                entry.apply_inserts(raw, b)
        # direkt nach dem Kopf (Zeile 4 = schließendes ---) ist erlaubt
        self.assertIn(b"---\nNach Kopf\n# Tag", entry.apply_inserts(raw, [{"nach_zeile": 4, "text": "Nach Kopf"}]))
        with self.assertRaises(entry.EntryError):
            entry.apply_inserts(b"\xff\xfe kaputt", [{"nach_zeile": 0, "text": "x"}])

    def test_apply_inserts_keeps_crlf_bom(self):
        raw = entry.BOM + "# Tag\r\n- eins\r\n- zwei".encode()
        new = entry.apply_inserts(raw, [{"nach_zeile": 2, "text": "- neu\n- noch"}])
        self.assertTrue(new.startswith(entry.BOM))
        self.assertEqual(new, entry.BOM + "# Tag\r\n- eins\r\n- neu\r\n- noch\r\n- zwei".encode())
        self.assertTrue(old_lines_kept(raw, new))

    def test_append_text(self):
        self.assertEqual(entry.append_text(b"# A\ntext", "neu"), b"# A\ntext\n\nneu\n")
        self.assertEqual(entry.append_text(b"# A\n\n", "neu"), b"# A\n\nneu\n")
        self.assertEqual(entry.append_text(b"", "neu"), b"neu\n")
        self.assertEqual(entry.append_text(b"# A\r\n", "a\nb"), b"# A\r\n\r\na\r\nb\r\n")

    def test_rules_nearest_files(self):
        with tempfile.TemporaryDirectory() as d:
            root = make_vault(Path(d), {
                "CLAUDE.md": "oben", "AGENTS.md": "agenten oben", "a/CLAUDE.md": "mitte",
                "a/b/Notiz.md": "x", "a/b/c/x.md": "y", "AGENTS.md.bak": "nein",
            })
            rules = entry.rules_for(root, "a/b/Notiz.md")
            self.assertEqual(rules, [("a/CLAUDE.md", "mitte"), ("AGENTS.md", "agenten oben")])
            self.assertEqual(entry.rules_for(root, "Wurzel.md"), [("CLAUDE.md", "oben"), ("AGENTS.md", "agenten oben")])
            (root / "a" / "CLAUDE.md").write_text("z" * (entry.RULES_MAX + 500))
            self.assertEqual(len(entry.rules_for(root, "a/b/Notiz.md")[0][1]), entry.RULES_MAX)

    def test_build_request_numbers_and_header(self):
        text = entry.build_request(NOTE, "Neuer Punkt", [("CLAUDE.md", "Regel 1")])
        self.assertIn("Regeln aus CLAUDE.md", text)
        self.assertIn("   8| - eins", text)
        self.assertIn("Zeilen 1 bis 4 sind der Kopfbereich", text)
        self.assertTrue(text.rstrip().endswith("Antworte nur mit dem JSON."))
        self.assertIn("Neuer Punkt", text)


@unittest.skipUnless(fts5_available(), "SQLite ohne FTS5")
class EntryApiTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        base = Path(self.tmp.name)
        self.home = base / "home"
        self.root = make_vault(base / "Tresor", {"Posteingang/2030-01-02.md": NOTE, "CLAUDE.md": "Tresor-Regel",
                                                  "Andere.md": "# Andere\n"})
        self.vid = api.add_vault(self.home, str(self.root), catalog=False)["id"]
        self.claude = make_fake(base)
        settings.save(self.home, {"claude_path": self.claude})
        self.log = base / "log.jsonl"
        self.clock = Clock()
        self.nid = "Posteingang/2030-01-02"
        self.file = self.root / "Posteingang" / "2030-01-02.md"
        FakeEnv(self, FAKE_CLAUDE_LOG=str(self.log), FAKE_CLAUDE_MODE="json")
        entry._proposals.clear()

    def answer(self, obj):
        FakeEnv(self, FAKE_CLAUDE_OUTPUT=json.dumps(obj))

    def test_note_marks_daily(self):
        self.assertTrue(api.note_view(self.home, self.vid, self.nid)["daily"])
        self.assertFalse(api.note_view(self.home, self.vid, "Andere")["daily"])

    def test_propose_with_fake_claude(self):
        self.answer({"einfuegungen": [{"nach_zeile": 9, "text": "- drei"}], "hinweis": "Unter Notizen."})
        before = self.file.read_bytes()
        r = api.entry_propose(self.home, self.vid, self.nid, {"entry": "drei", "with_time": True}, clock=self.clock)
        self.assertEqual(r["hinweis"], "Unter Notizen.")
        self.assertEqual(r["engine"], "claude_code")
        self.assertEqual(r["entry"], "09:05 – drei")
        self.assertIn(["+", "- drei"], r["diff"])
        self.assertEqual(self.file.read_bytes(), before)  # noch nichts geschrieben
        call = json.loads(self.log.read_text().splitlines()[0])
        self.assertIn("09:05 – drei", call["stdin"])
        self.assertIn("Tresor-Regel", call["stdin"])
        argv = call["argv"]
        self.assertEqual(argv[argv.index("--tools") + 1], "")
        for flag in ("--no-session-persistence", "--json-schema"):
            self.assertIn(flag, argv)
        self.assertEqual(argv[argv.index("--permission-prompts") + 1], "none")
        self.assertTrue(call["cwd"].endswith("Posteingang"))
        res = api.entry_accept(self.home, self.vid, self.nid, {"id": r["id"], "expected": r["expected"]},
                               clock=self.clock)
        self.assertIn(b"- zwei\n- drei\n", self.file.read_bytes())
        self.assertTrue(old_lines_kept(before, self.file.read_bytes()))
        self.assertEqual(res["fp"], vw.fingerprint(self.file))
        # ein zweites Übernehmen geht nicht
        with self.assertRaises(api.ApiError) as cm:
            api.entry_accept(self.home, self.vid, self.nid, {"id": r["id"], "expected": res["fp"]}, clock=self.clock)
        self.assertEqual(cm.exception.status, 410)

    def test_propose_bad_json_no_change(self):
        before = self.file.read_bytes()
        for out in ({"einfuegungen": [{"nach_zeile": 2, "text": "Kopf"}], "hinweis": ""},
                    {"einfuegungen": [{"nach_zeile": 500, "text": "x"}], "hinweis": ""},
                    {"einfuegungen": [], "hinweis": "nichts"}, {"etwas": 1}):
            self.answer(out)
            with self.assertRaises(api.ApiError) as cm:
                api.entry_propose(self.home, self.vid, self.nid, {"entry": "x"}, clock=self.clock)
            self.assertEqual(cm.exception.status, 422)
        FakeEnv(self, FAKE_CLAUDE_MODE="garbage")
        with self.assertRaises(api.ApiError) as cm:
            api.entry_propose(self.home, self.vid, self.nid, {"entry": "x"}, clock=self.clock)
        self.assertEqual(cm.exception.status, 502)
        self.assertEqual(self.file.read_bytes(), before)
        self.assertEqual(entry._proposals, {})
        with self.assertRaises(api.ApiError):
            api.entry_propose(self.home, self.vid, self.nid, {"entry": "  "}, clock=self.clock)

    def test_propose_api_engine(self):
        sent = []

        class Resp(io.BytesIO):
            def __enter__(self):
                return self

            def __exit__(self, *a):
                return False

        def urlopen(req, timeout=None):
            sent.append(req)
            body = {"stop_reason": "end_turn", "content": [{"type": "text", "text": json.dumps(
                {"einfuegungen": [{"nach_zeile": 0, "text": "Oben"}], "hinweis": "ok"})}]}
            return Resp(json.dumps(body).encode())
        key = "sk-ant-" + "k" * 30

        def runner(args, inp=None):
            if "find-generic-password" in args:
                return 0, key + "\n"
            return 1, ""
        r = api.entry_propose(self.home, self.vid, self.nid, {"entry": "x", "engine": "api"}, runner=runner,
                              urlopen=urlopen, clock=self.clock)
        self.assertEqual(r["engine"], "api")
        self.assertIn(["+", "Oben"], r["diff"])
        body = json.loads(sent[0].data)
        self.assertEqual(body["output_config"]["format"]["type"], "json_schema")
        self.assertEqual(body["model"], "claude-opus-5-5")
        self.assertNotIn(key, json.dumps(r))

    def test_propose_without_claude_offers_api(self):
        settings.save(self.home, {"claude_path": "/gibt/es/nicht/claude"})
        r = api.entry_propose(self.home, self.vid, self.nid, {"entry": "x"}, runner=lambda a, i=None: (1, ""),
                              clock=self.clock)
        self.assertEqual(r, {"ask": "no_claude", "key": False})

    def test_accept_backs_up_first(self):
        self.answer({"einfuegungen": [{"nach_zeile": 9, "text": "- drei"}], "hinweis": ""})
        before = self.file.read_bytes()
        r = api.entry_propose(self.home, self.vid, self.nid, {"entry": "drei"}, clock=self.clock)
        res = api.entry_accept(self.home, self.vid, self.nid, {"id": r["id"], "expected": r["expected"]},
                               clock=self.clock)
        b = backup.info(self.home, self.vid, res["backup"])
        self.assertTrue(b["single"])
        self.assertEqual(b["reason"], "vor Eintrag")
        saved = backup.backup_dir(self.home, self.vid, res["backup"]) / "dateien" / "Posteingang" / "2030-01-02.md"
        self.assertEqual(saved.read_bytes(), before)

    def test_accept_conflict(self):
        self.answer({"einfuegungen": [{"nach_zeile": 9, "text": "- drei"}], "hinweis": ""})
        r = api.entry_propose(self.home, self.vid, self.nid, {"entry": "drei"}, clock=self.clock)
        self.file.write_text(NOTE + "von Hand\n", encoding="utf-8")
        changed = self.file.read_bytes()
        with self.assertRaises(api.ApiError) as cm:
            api.entry_accept(self.home, self.vid, self.nid, {"id": r["id"], "expected": r["expected"]},
                             clock=self.clock)
        self.assertEqual(cm.exception.status, 409)
        self.assertEqual(self.file.read_bytes(), changed)
        self.assertEqual(backup.list_backups(self.home, self.vid), [])
        # fremder Fingerabdruck aus der Oberfläche
        with self.assertRaises(api.ApiError) as cm:
            api.entry_accept(self.home, self.vid, self.nid, {"id": r["id"], "expected": "falsch"}, clock=self.clock)
        self.assertEqual(cm.exception.status, 409)

    def test_accept_expired_with_fixed_clock(self):
        self.answer({"einfuegungen": [{"nach_zeile": 9, "text": "- drei"}], "hinweis": ""})
        r = api.entry_propose(self.home, self.vid, self.nid, {"entry": "drei"}, clock=self.clock)
        later = Clock(self.clock.t + timedelta(minutes=31))
        with self.assertRaises(api.ApiError) as cm:
            api.entry_accept(self.home, self.vid, self.nid, {"id": r["id"], "expected": r["expected"]}, clock=later)
        self.assertEqual(cm.exception.status, 410)
        self.assertIn(b"- zwei\n\n", self.file.read_bytes())
        # nach 29 Minuten geht es noch
        r = api.entry_propose(self.home, self.vid, self.nid, {"entry": "drei"}, clock=self.clock)
        api.entry_accept(self.home, self.vid, self.nid, {"id": r["id"], "expected": r["expected"]},
                         clock=Clock(self.clock.t + timedelta(minutes=29)))
        self.assertIn(b"- drei", self.file.read_bytes())

    def test_cancel_drops_proposal(self):
        self.answer({"einfuegungen": [{"nach_zeile": 9, "text": "- drei"}], "hinweis": ""})
        r = api.entry_propose(self.home, self.vid, self.nid, {"entry": "drei"}, clock=self.clock)
        api.entry_cancel(self.home, {"id": r["id"]})
        with self.assertRaises(api.ApiError) as cm:
            api.entry_accept(self.home, self.vid, self.nid, {"id": r["id"], "expected": r["expected"]},
                             clock=self.clock)
        self.assertEqual(cm.exception.status, 410)

    def test_append_with_time_fixed_clock(self):
        fp = api.note_view(self.home, self.vid, self.nid)["fp"]
        res = api.entry_append(self.home, self.vid, self.nid, {"entry": "Anruf erledigt", "with_time": True,
                                                                "expected": fp}, clock=self.clock)
        self.assertTrue(self.file.read_text().endswith("- [ ] A\n\n09:05 – Anruf erledigt\n"))
        self.assertEqual(res["entry"], "09:05 – Anruf erledigt")
        self.assertEqual(backup.info(self.home, self.vid, res["backup"])["reason"], "vor Eintrag")
        with self.assertRaises(api.ApiError) as cm:  # alter Fingerabdruck
            api.entry_append(self.home, self.vid, self.nid, {"entry": "x", "expected": fp}, clock=self.clock)
        self.assertEqual(cm.exception.status, 409)
        api.entry_append(self.home, self.vid, self.nid, {"entry": "ohne Zeit", "expected": res["fp"]},
                         clock=self.clock)
        self.assertTrue(self.file.read_text().endswith("Anruf erledigt\n\nohne Zeit\n"))


if __name__ == "__main__":
    unittest.main()


class WordDiffTests(unittest.TestCase):
    def test_word_diff_ranges(self):
        from thebrain.worddiff import add_word_ranges, word_ranges
        ra, rb = word_ranges("Das Haus hat drei Zimmer.", "Das Haus hat vier große Zimmer.")
        self.assertEqual(["Das Haus hat drei Zimmer."[a:b] for a, b in ra], ["drei"])
        self.assertEqual(["Das Haus hat vier große Zimmer."[a:b] for a, b in rb], ["vier große"])
        lines = add_word_ranges([[" ", "gleich"], ["-", "alt eins"], ["-", "ganz anders xyz"], ["+", "neu eins"],
                                 ["+", "völlig fremde Zeile qqq"], ["+", "nur neu"], ["@", "@@ -1 +1 @@"]])
        self.assertEqual(lines[0], [" ", "gleich"])
        self.assertEqual(lines[1], ["-", "alt eins", [[0, 3]]])
        self.assertEqual(lines[3], ["+", "neu eins", [[0, 3]]])
        self.assertEqual(len(lines[2]), 2)  # zu verschieden: keine Wortmarken
        self.assertEqual(len(lines[5]), 2)  # ohne Partner
        d = entry.diff_lines(b"# A\nDas Haus hat drei Zimmer.\n", b"# A\nDas Haus hat vier Zimmer.\n")
        self.assertIn(["+", "Das Haus hat vier Zimmer.", [[13, 17]]], d)


@unittest.skipUnless(fts5_available(), "SQLite ohne FTS5")
class UndoTests(unittest.TestCase):
    def setUp(self):
        from thebrain import comments
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        base = Path(self.tmp.name)
        self.home = base / "home"
        self.root = make_vault(base / "Tresor", {"a.md": "# A\n- [ ] eins\nText\n"})
        self.vid = api.add_vault(self.home, str(self.root), catalog=False)["id"]
        api.reindex(self.home, self.vid, force=True)
        self.clock = Clock()
        self.file = self.root / "a.md"
        self.comments = comments

    def done(self):
        fp = vw.fingerprint(self.file)
        return api.task_done(self.home, self.vid, {"id": "a", "line": 2, "text": "eins", "fp": fp}, clock=self.clock)

    def test_undo_restores_when_unchanged(self):
        res = self.done()
        self.assertIn(b"- [x] eins", self.file.read_bytes())
        u = api.undo(self.home, self.vid, {"backup": res["backup"], "path": res["path"], "fp": res["fp"]}, clock=self.clock)
        self.assertEqual(self.file.read_text(encoding="utf-8"), "# A\n- [ ] eins\nText\n")
        self.assertEqual(backup.info(self.home, self.vid, u["backup"])["reason"], "vor Zurücknehmen")
        self.assertEqual(u["fp"], vw.fingerprint(self.file))

    def test_undo_refuses_when_changed(self):
        res = self.done()
        self.file.write_text("# A\n- [x] eins\nText\nvon Hand\n", encoding="utf-8")
        with self.assertRaises(api.ApiError) as cm:
            api.undo(self.home, self.vid, {"backup": res["backup"], "path": res["path"], "fp": res["fp"]}, clock=self.clock)
        self.assertEqual(cm.exception.status, 409)
        self.assertIn("von Hand", self.file.read_text(encoding="utf-8"))
        for bad in ({}, {"backup": res["backup"], "path": "a.md"}, {"backup": "x", "path": "a.md", "fp": res["fp"]}):
            with self.assertRaises(api.ApiError):
                api.undo(self.home, self.vid, bad, clock=self.clock)

    def test_undo_reopens_comments(self):
        c = self.comments
        r = c.add(self.root, "Kommentare", "a.md", self.file.read_text(encoding="utf-8"), "Text", 3, None, "x", self.clock(), "")
        kid = r["comment"]["id"]
        res = self.done()
        c.mark_done(self.root, "Kommentare", "a.md", [kid], self.clock())
        u = api.undo(self.home, self.vid, {"backup": res["backup"], "path": res["path"], "fp": res["fp"],
                                           "comments": [kid, "k-ffff", "kaputt"]}, clock=self.clock)
        self.assertEqual(u["reopened"], [kid])
        status = c.list_for(self.root, "Kommentare", "a.md", "")["comments"][0]["status"]
        self.assertEqual(status, "offen")
