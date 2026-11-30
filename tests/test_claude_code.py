import json
import os
import select
import stat
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from thebrain import claude_code, settings

FAKE = Path(__file__).resolve().parent / "fake_claude.py"


def make_fake(folder: Path, name="claude") -> str:
    """Ausführbares Ersatz-Programm, das tests/fake_claude.py mit diesem Python startet."""
    p = Path(folder) / name
    p.write_text(f'#!/bin/sh\nexec "{sys.executable}" "{FAKE}" "$@"\n', encoding="utf-8")
    p.chmod(p.stat().st_mode | stat.S_IXUSR | stat.S_IXGRP | stat.S_IXOTH)
    return str(p)


class FakeEnv:
    """Setzt Umgebungsvariablen für das Ersatz-Programm und stellt sie danach wieder her."""
    def __init__(self, test, **kw):
        for k, v in kw.items():
            old = os.environ.get(k)
            os.environ[k] = v
            test.addCleanup(lambda k=k, old=old: os.environ.pop(k, None) if old is None else os.environ.__setitem__(k, old))


class FindTests(unittest.TestCase):
    def test_find_claude_order(self):
        asked = []

        def which(p):
            asked.append(p)
            return p == "/usr/local/bin/claude"
        found = claude_code.find_claude({}, which=which, runner=lambda a, i=None: (1, ""), expand=lambda p: p.replace("~", "/H"))
        self.assertEqual(found, "/usr/local/bin/claude")
        self.assertEqual(asked, ["/H/.local/bin/claude", "/opt/homebrew/bin/claude", "/usr/local/bin/claude"])
        # nichts an den üblichen Orten: Anmelde-Shell
        calls = []

        def runner(args, inp=None):
            calls.append(args)
            return 0, "/x/y/claude\n"
        found = claude_code.find_claude({}, which=lambda p: p == "/x/y/claude", runner=runner)
        self.assertEqual(found, "/x/y/claude")
        self.assertEqual(calls, [["/bin/zsh", "-lc", "command -v claude"]])
        self.assertIsNone(claude_code.find_claude({}, which=lambda p: False, runner=lambda a, i=None: (1, "")))

    def test_find_claude_settings_first(self):
        asked = []

        def which(p):
            asked.append(p)
            return True
        self.assertEqual(claude_code.find_claude({"claude_path": "/eigen/claude"}, which=which), "/eigen/claude")
        self.assertEqual(asked, ["/eigen/claude"])
        # eigener Pfad ungültig: kein stilles Ausweichen
        self.assertIsNone(claude_code.find_claude({"claude_path": "/eigen/claude"}, which=lambda p: p != "/eigen/claude"))
        # gemerkter Fund vor den üblichen Orten
        asked.clear()
        claude_code.find_claude({"claude_found": "/gemerkt/claude"}, which=which)
        self.assertEqual(asked, ["/gemerkt/claude"])

    def test_version(self):
        with tempfile.TemporaryDirectory() as d:
            self.assertEqual(claude_code.version(make_fake(Path(d))), "2.1.332")
        self.assertEqual(claude_code.version("/x", runner=lambda a, i=None: (1, "")), "")

    def test_settings_clean_and_check(self):
        with tempfile.TemporaryDirectory() as d:
            s = settings.load(d)
            self.assertEqual(s["entry_engine"], "claude_code")
            self.assertEqual(s["handoff_level"], "bearbeiten")
            s = settings.save(d, {"claude_path": "/opt/x/claude", "run_minutes": 10, "entry_engine": "api"})
            self.assertEqual((s["claude_path"], s["run_minutes"], s["entry_engine"]), ("/opt/x/claude", 10, "api"))
            for bad in ({"claude_path": "relativ/claude"}, {"run_minutes": 500}, {"handoff_level": "alles"},
                        {"unbekannt": 1}):
                with self.assertRaises(ValueError):
                    settings.save(d, bad)
            Path(d, "settings.json").write_text('{"run_minutes": "x", "handoff_mode": "irgendwas"}')
            self.assertEqual(settings.load(d)["run_minutes"], 30)


class RunTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.dir = Path(self.tmp.name)
        self.claude = make_fake(self.dir)
        self.log = self.dir / "log.jsonl"
        FakeEnv(self, FAKE_CLAUDE_LOG=str(self.log), THEBRAIN_TOKEN="geheimes-token-123")

    def entries(self):
        return [json.loads(x) for x in self.log.read_text(encoding="utf-8").splitlines()]

    def test_prompt_via_stdin_not_argv(self):
        FakeEnv(self, FAKE_CLAUDE_MODE="json", FAKE_CLAUDE_OUTPUT='{"a": 1}')
        prompt = "Geheimer Auftrag mit Umlauten äöü\n" + "x" * 200_000
        data = claude_code.run_json(self.claude, self.dir, prompt, ["--output-format", "json"], timeout=60)
        self.assertEqual(data["structured_output"], {"a": 1})
        e = self.entries()[0]
        self.assertEqual(e["stdin"], prompt)
        self.assertNotIn("Geheimer", " ".join(e["argv"]))
        self.assertEqual(e["argv"][:3], ["-p", "--output-format", "json"])
        self.assertEqual(os.path.realpath(e["cwd"]), os.path.realpath(self.dir))
        self.assertTrue(e["pgid_is_own"])  # eigene Prozessgruppe

    def test_env_without_token(self):
        FakeEnv(self, FAKE_CLAUDE_MODE="json")
        claude_code.run_json(self.claude, self.dir, "x", [], timeout=60)
        self.assertFalse(self.entries()[0]["token"])
        env = claude_code.child_env("/a/b/claude", {"PATH": "/usr/bin", "THEBRAIN_TOKEN": "t", "HOME": "/h"})
        self.assertNotIn("THEBRAIN_TOKEN", env)
        self.assertTrue(env["PATH"].startswith("/a/b" + os.pathsep))
        self.assertIn("/opt/homebrew/bin", env["PATH"].split(os.pathsep))

    def test_run_json_errors(self):
        FakeEnv(self, FAKE_CLAUDE_MODE="error")
        with self.assertRaises(claude_code.ClaudeCodeError) as cm:
            claude_code.run_json(self.claude, self.dir, "x", [], timeout=60)
        self.assertIn("Nicht angemeldet", str(cm.exception))
        FakeEnv(self, FAKE_CLAUDE_MODE="garbage")
        with self.assertRaises(claude_code.ClaudeCodeError):
            claude_code.run_json(self.claude, self.dir, "x", [], timeout=60)

    def test_run_json_timeout_kills_group(self):
        r, w = os.pipe()
        self.addCleanup(os.close, r)
        FakeEnv(self, FAKE_CLAUDE_MODE="hang", FAKE_CLAUDE_HOLD_FD=str(w))

        def popen(args, **kw):
            return subprocess.Popen(args, pass_fds=(w,), **kw)
        with self.assertRaises(claude_code.ClaudeCodeError):
            claude_code.run_json(self.claude, self.dir, "x", [], timeout=1, popen=popen)
        os.close(w)
        # Enkel beendet: niemand hält das Schreib-Ende mehr offen, also kommt sofort das Dateiende
        ready, _, _ = select.select([r], [], [], 30)
        self.assertTrue(ready)
        self.assertEqual(os.read(r, 1), b"")

    def test_stream_events(self):
        FakeEnv(self, FAKE_CLAUDE_MODE="stream")
        proc = claude_code.start_stream(self.claude, self.dir, "Auftrag", ["--output-format", "stream-json"])
        events = [e for line in proc.stdout for e in claude_code.parse_event(line)]
        proc.wait()
        claude_code.close_pipes(proc)
        self.assertEqual([e["kind"] for e in events], ["init", "text", "tool", "text", "result"])
        self.assertEqual(self.entries()[0]["stdin"], "Auftrag")


class ParseTests(unittest.TestCase):
    def test_parse_event_kinds(self):
        P = claude_code.parse_event
        self.assertEqual(P('{"type":"system","subtype":"init","session_id":"s","permissionMode":"auto","model":"m"}'),
                         [{"kind": "init", "session": "s", "mode": "auto", "model": "m"}])
        ev = P(json.dumps({"type": "assistant", "message": {"content": [
            {"type": "thinking", "thinking": ""}, {"type": "text", "text": "Hallo"},
            {"type": "tool_use", "name": "Edit", "input": {"file_path": "/v/a.md", "old_string": "x"}},
            {"type": "tool_use", "name": "Bash", "input": {"command": "ls -la"}}]}}))
        self.assertEqual(ev, [{"kind": "text", "text": "Hallo"}, {"kind": "tool", "name": "Edit", "target": "/v/a.md"},
                              {"kind": "tool", "name": "Bash", "target": "ls -la"}])
        res = P(json.dumps({"type": "result", "session_id": "s", "duration_ms": 5, "total_cost_usd": 0.5,
                            "result": "ok", "is_error": False,
                            "permission_denials": [{"tool_name": "Write", "tool_input": {"file_path": "/x"}}]}))[0]
        self.assertEqual(res["kind"], "result")
        self.assertEqual(res["denials"], [{"tool": "Write", "target": "/x"}])
        self.assertEqual((res["session"], res["duration_ms"], res["cost"], res["error"]), ("s", 5, 0.5, False))

    def test_parse_event_ignores_garbage(self):
        for line in ("", "kein json", "[]", "null", '{"type":"stream_event"}', '{"type":"user","message":{}}',
                     '{"type":"assistant","message":"x"}', '{"type":"assistant","message":{"content":[1,"a"]}}',
                     b'\xff\xfe', '{"type":"system","subtype":"status"}'):
            self.assertEqual(claude_code.parse_event(line), [], line)


if __name__ == "__main__":
    unittest.main()
