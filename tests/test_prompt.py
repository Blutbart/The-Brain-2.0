import io
import json
import logging
import os
import shlex
import subprocess
import tempfile
import threading
import unittest
import urllib.error
from datetime import datetime
from pathlib import Path

from tests.helpers import make_vault
from tests.test_server import Client, TOKEN
from thebrain import api, claude_api, config, keychain, plans, prompt

NOW = datetime(2026, 3, 4, 5, 6)
KEY = "sk-test-" + "A1b2_" * 8


def H(text, level=2):
    return {"type": "heading", "level": level, "text": text}


def T(text):
    return {"type": "text", "text": text}


class FakeSecurity:
    """Ersetzt /usr/bin/security: merkt sich Aufrufe und einen Schlüssel."""
    def __init__(self):
        self.calls = []
        self.key = None

    def __call__(self, args, input_text=None):
        self.calls.append((list(args), input_text))
        if args[:2] == [keychain.SECURITY, "-i"]:
            parts = input_text.split()
            self.key = parts[parts.index("-w") + 1]
            return 0, ""
        if "find-generic-password" in args:
            if self.key is None:
                return 44, ""
            return 0, (self.key + "\n") if "-w" in args else "keychain: ...\n"
        if "delete-generic-password" in args:
            self.key = None
            return 0, ""
        return 0, ""


class BuildPromptTests(unittest.TestCase):
    def test_prompt_sections_order(self):
        blocks = [H("Offene Punkte"), T("Frage A"), H("Aufgabe"), T("Baue X"), H("Ziel"), T("Ziel Z"),
                  H("Fertig, wenn …"), T("Tests grün"), H("Grenzen"), T("Nur Standardbibliothek"),
                  H("Kontext"), T("Hintergrund K")]
        profile = {"intro": "VORSPANN", "limits": "Keine Geheimnisse", "done": "- Bericht", "outro": "SCHLUSS"}
        text = prompt.build_prompt(blocks, profile, [], "Mein Plan")
        heads = [ln for ln in text.splitlines() if ln.startswith("## ")]
        self.assertEqual(heads, ["## " + s for s in prompt.SECTIONS])
        self.assertTrue(text.startswith("VORSPANN\n\n# Mein Plan"))
        self.assertTrue(text.rstrip().endswith("SCHLUSS"))
        grenzen = text.split("## Grenzen")[1].split("## ")[0]
        self.assertIn("Nur Standardbibliothek", grenzen)
        self.assertIn("- Keine Geheimnisse", grenzen)
        self.assertIn("- Bericht", text.split("## Fertig, wenn …")[1])

    def test_unknown_heading_goes_to_context(self):
        blocks = [T("Vorab"), H("Ziel"), T("Z"), H("Technik"), T("Python"), H("Detail", 3), T("klein"),
                  {"type": "image", "alt": "Skizze", "src": "P-bilder/bild-1.png"}]
        text = prompt.build_prompt(blocks, {}, [], "", image_path=lambda s: "/abs/" + s)
        kontext = text.split("## Kontext")[1]
        for part in ("Vorab", "### Technik", "Python", "### Detail", "klein", "Skizze: /abs/P-bilder/bild-1.png"):
            self.assertIn(part, kontext)
        self.assertNotIn("Python", text.split("## Kontext")[0])
        self.assertNotIn("## Aufgabe", text)  # leere Abschnitte fallen weg

    def test_tables_and_code_kept(self):
        blocks = [H("Aufgabe"), {"type": "table", "rows": [["a", "b"], ["1", "2"]]},
                  {"type": "code", "lang": "sh", "text": "echo hi"}]
        text = prompt.build_prompt(blocks, {}, [])
        self.assertIn("| a | b |", text)
        self.assertIn("```sh\necho hi\n```", text)

    def test_never_starts_with_dash(self):
        text = prompt.build_prompt([], {"intro": "- Liste"}, [])
        self.assertFalse(text.startswith("-"))


class SourceTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = make_vault(Path(self.tmp.name) / "T", {
            "CLAUDE.md": "Regeln ```mit Zaun```", "Projekte/Alpha/STATUS.md": "x" * (prompt.SOURCE_MAX + 50)})

    def test_sources_filled_and_truncated(self):
        src = prompt.read_sources(self.root, ["CLAUDE.md", "{projekt}/STATUS.md"], "Projekte/Alpha")
        self.assertEqual([s["path"] for s in src], ["CLAUDE.md", "Projekte/Alpha/STATUS.md"])
        self.assertTrue(all(s["found"] for s in src))
        self.assertFalse(src[0]["cut"])
        self.assertTrue(src[1]["cut"])
        self.assertEqual(len(src[1]["text"]), prompt.SOURCE_MAX)
        text = prompt.build_prompt([], {}, src)
        kontext = text.split("## Kontext")[1]
        self.assertIn("Datei `CLAUDE.md`:", kontext)
        self.assertIn("Regeln ```mit Zaun```", kontext)
        self.assertIn("````", kontext)  # längerer Zaun als im Inhalt
        self.assertIn("Datei `Projekte/Alpha/STATUS.md` (gekürzt):", kontext)

    def test_missing_source_noted(self):
        src = prompt.read_sources(self.root, ["FEHLT.md", "{projekt}/STATUS.md"], "Projekte/Beta")
        self.assertEqual([s["found"] for s in src], [False, False])
        text = prompt.build_prompt([], {}, src)
        self.assertIn("Datei `FEHLT.md`: nicht gefunden.", text)

    def test_sources_stay_in_vault(self):
        outside = Path(self.tmp.name) / "geheim.md"
        outside.write_text("GEHEIM", encoding="utf-8")
        os.symlink(outside, self.root / "link.md")
        src = prompt.read_sources(self.root, ["link.md"], "x")
        self.assertFalse(src[0]["found"])
        with self.assertRaises(ValueError):
            prompt.check_source("../geheim.md")


class ProfileTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.home = Path(self.tmp.name)

    def test_defaults_without_file(self):
        s = prompt.load_settings(self.home)
        self.assertEqual([p["name"] for p in s["profiles"]],
                         ["Claude Code – Umsetzung", "Claude – Planung", "Kurz"])
        self.assertEqual(s["model"], prompt.DEFAULT_MODEL)

    def test_profiles_validation(self):
        for bad in ([], "x", [{"name": ""}], [{"name": "A", "sources": ["../x"]}], [{"name": "A", "intro": 3}],
                    [{"name": "A" * 200}], [{"name": "A", "sources": ["/etc/passwd"]}],
                    [{"name": "A"}] * (prompt.MAX_PROFILES + 1)):
            with self.assertRaises(ValueError, msg=repr(bad)[:80]):
                prompt.check_profiles(bad)
        out = prompt.check_profiles([{"id": "a", "name": " Eins ", "sources": "CLAUDE.md\n\n{projekt}/STATUS.md"},
                                     {"id": "a", "name": "Zwei", "limits": ["x", "y"]}])
        self.assertEqual(out[0]["name"], "Eins")
        self.assertEqual(out[0]["sources"], ["CLAUDE.md", "{projekt}/STATUS.md"])
        self.assertNotEqual(out[1]["id"], "a")  # doppelte Kennung neu vergeben
        self.assertEqual(out[1]["limits"], "x\ny")
        with self.assertRaises(ValueError):
            prompt.check_model("gpt; rm -rf")

    def test_save_and_reload(self):
        prompt.save_settings(self.home, {"profiles": [{"name": "Nur eins"}], "model": "claude-sonnet-5-5"})
        s = prompt.load_settings(self.home)
        self.assertEqual([p["name"] for p in s["profiles"]], ["Nur eins"])
        self.assertEqual(s["model"], "claude-sonnet-5-5")
        (self.home / "profiles.json").write_text("{kaputt", encoding="utf-8")
        self.assertEqual(len(prompt.load_settings(self.home)["profiles"]), 3)


class HandoffTests(unittest.TestCase):
    def test_handoff_command_quotes(self):
        folder = "/Users/x/Mein Ordner/'; rm -rf ~; echo '"
        pf = "/tmp/a b/$(whoami).md"
        cmd = prompt.handoff_command(folder, pf)
        self.assertIn("cd -- " + shlex.quote(folder) + " ||", cmd)
        self.assertIn('exec claude "$(cat -- ' + shlex.quote(pf) + ')"', cmd)
        # Die Shell zerlegt die cd-Zeile in genau drei Teile, der Ordner bleibt ein Stück
        line = next(ln for ln in cmd.splitlines() if ln.startswith("cd -- "))
        self.assertEqual(shlex.split(line.split(" ||")[0]), ["cd", "--", folder])

    def test_handoff_writes_files_and_opens_terminal(self):
        with tempfile.TemporaryDirectory() as tmp:
            home, folder = Path(tmp) / "home", Path(tmp) / "Ordner mit Leerzeichen"
            folder.mkdir()
            calls = []
            prompt.handoff(home, folder, "Mach etwas", calls.append)
            self.assertEqual(len(calls), 1)
            self.assertEqual(calls[0][:3], ["/usr/bin/open", "-a", "Terminal"])
            cf = Path(calls[0][3])
            self.assertTrue(cf.name.endswith(".command"))
            self.assertTrue(os.access(cf, os.X_OK))
            pf = cf.with_suffix(".md")
            self.assertEqual(pf.read_text(encoding="utf-8"), "Mach etwas")
            self.assertEqual(oct(pf.stat().st_mode & 0o777), "0o600")
            with self.assertRaises(ValueError):
                prompt.handoff(home, folder, "  ", calls.append)

    def test_handoff_backs_up_before_terminal(self):
        with tempfile.TemporaryDirectory() as tmp:
            home, folder = Path(tmp) / "home", Path(tmp) / "Ordner"
            folder.mkdir()
            order = []
            prompt.handoff(home, folder, "Los", lambda a: order.append("terminal"),
                           before=lambda: order.append("sicherung"))
            self.assertEqual(order, ["sicherung", "terminal"])
            # schlägt die Sicherung fehl, öffnet sich kein Terminal
            order.clear()

            def boom():
                raise RuntimeError("x")
            with self.assertRaises(RuntimeError):
                prompt.handoff(home, folder, "Los", lambda a: order.append("terminal"), before=boom)
            self.assertEqual(order, [])

    @unittest.skipUnless(Path("/bin/sh").exists(), "keine Shell")
    def test_handoff_command_runs_in_shell(self):
        """Mit einem Ersatz-„claude“ prüfen, dass Ordner und Prompt unverändert ankommen."""
        with tempfile.TemporaryDirectory() as tmp:
            tmp = Path(tmp)
            folder = tmp / "Ord ner $HOME"
            folder.mkdir()
            pf = tmp / "p'x.md"
            pf.write_text('Zeile 1\n"Zitat" $(echo böse) `x`', encoding="utf-8")
            bin_dir = tmp / "bin"
            bin_dir.mkdir()
            fake = bin_dir / "claude"
            fake.write_text('#!/bin/sh\npwd > "$OUT"\nprintf %s "$1" >> "$OUT"\n', encoding="utf-8")
            fake.chmod(0o755)
            script = prompt.handoff_command(str(folder), str(pf)).split("\n", 1)[1]  # ohne zsh-Zeile
            out = tmp / "out.txt"
            env = {"PATH": f"{bin_dir}:/usr/bin:/bin", "HOME": str(tmp), "OUT": str(out)}
            subprocess.run(["/bin/sh", "-c", script], env=env, check=True, timeout=20)
            got = out.read_text(encoding="utf-8")
            self.assertEqual(got, f"{folder}\n" + 'Zeile 1\n"Zitat" $(echo böse) `x`')


class KeychainTests(unittest.TestCase):
    def test_keychain_uses_stdin_not_argv(self):
        sec = FakeSecurity()
        keychain.set_key(KEY, sec)
        args, stdin = sec.calls[0]
        self.assertEqual(args, [keychain.SECURITY, "-i"])
        self.assertNotIn(KEY, " ".join(args))
        self.assertIn(KEY, stdin)
        self.assertIn(f'-s "{keychain.SERVICE}"', stdin)
        self.assertTrue(keychain.has_key(sec))
        self.assertEqual(keychain.get_key(sec), KEY)
        for a, _ in sec.calls:
            self.assertNotIn(KEY, " ".join(a))
        keychain.delete_key(sec)
        self.assertFalse(keychain.has_key(sec))
        with self.assertRaises(keychain.KeychainError):
            keychain.get_key(sec)

    def test_key_format_checked(self):
        sec = FakeSecurity()
        for bad in ("kurz", KEY + " -w x", KEY + "\nadd-generic-password", 'a"b' * 10, "", None, 5):
            with self.assertRaises(ValueError, msg=repr(bad)):
                keychain.set_key(bad, sec)
        self.assertEqual(sec.calls, [])

    def test_missing_security_is_no_key(self):
        self.assertFalse(keychain.has_key(lambda a, i=None: (127, "")))


class ApiCallTests(unittest.TestCase):
    def test_api_request_built_without_network(self):
        req = claude_api.build_request(KEY, "claude-opus-5-5", "Hallo")
        self.assertEqual(req.full_url, claude_api.URL)
        self.assertEqual(req.get_method(), "POST")
        self.assertEqual(req.get_header("X-api-key"), KEY)
        self.assertEqual(req.get_header("Anthropic-version"), claude_api.API_VERSION)
        body = json.loads(req.data.decode("utf-8"))
        self.assertEqual(body["model"], "claude-opus-5-5")
        self.assertEqual(body["messages"], [{"role": "user", "content": "Hallo"}])
        self.assertNotIn(KEY, req.data.decode("utf-8"))
        for k in ("temperature", "thinking", "top_p"):
            self.assertNotIn(k, body)

    def test_parse_response(self):
        ok = {"stop_reason": "end_turn", "content": [{"type": "thinking", "thinking": "..."},
                                                     {"type": "text", "text": "Besser."}]}
        self.assertEqual(claude_api.parse_response(ok), "Besser.\n")
        with self.assertRaises(claude_api.ApiCallError):
            claude_api.parse_response({"stop_reason": "refusal", "content": []})

    def test_key_never_in_response_or_log(self):
        def failing(req, timeout=None):
            raise urllib.error.HTTPError(req.full_url, 400, "x", {}, io.BytesIO(
                json.dumps({"error": {"message": f"bad header {KEY}"}}).encode()))
        stream = io.StringIO()
        handler = logging.StreamHandler(stream)
        logging.getLogger().addHandler(handler)
        self.addCleanup(logging.getLogger().removeHandler, handler)
        with self.assertRaises(claude_api.ApiCallError) as cm:
            claude_api.sharpen(KEY, "claude-opus-5-5", "x", urlopen=failing)
        self.assertNotIn(KEY, str(cm.exception))
        self.assertIn("***", str(cm.exception))

        def down(req, timeout=None):
            raise urllib.error.URLError(f"no route {KEY}")
        with self.assertRaises(claude_api.ApiCallError) as cm:
            claude_api.sharpen(KEY, "claude-opus-5-5", "x", urlopen=down)
        self.assertNotIn(KEY, str(cm.exception))
        self.assertNotIn(KEY, stream.getvalue())


class FakeResponse:
    def __init__(self, data):
        self.data = json.dumps(data).encode()

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False

    def read(self):
        return self.data


class PromptRouteTests(unittest.TestCase):
    def setUp(self):
        from thebrain.server import make_server
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        base = Path(self.tmp.name)
        self.home = base / "home"
        self.root = make_vault(base / "T", {"CLAUDE.md": "Tresor-Regeln", "a.md": "# A"})
        self.v = config.add_vault(self.home, self.root)
        self.sec = FakeSecurity()
        self.requests = []

        def urlopen(req, timeout=None):
            self.requests.append(req)
            return FakeResponse({"stop_reason": "end_turn", "content": [{"type": "text", "text": "Geschärft"}]})
        self.server = make_server(self.home, TOKEN, 0, runner=self.sec, urlopen=urlopen)
        threading.Thread(target=self.server.serve_forever, daemon=True).start()
        self.addCleanup(self.server.server_close)
        self.addCleanup(self.server.shutdown)
        self.c = Client(self.server.server_address[1])
        plans.create_plan(self.root, self.v, "Plan A", NOW)

    def test_prompt_from_plan(self):
        st, res = self.c.json("POST", f"/api/v/{self.v.id}/plan/prompt?id=Plan A".replace(" ", "%20"),
                              {"profile": "umsetzung"})
        self.assertEqual(st, 200)
        self.assertIn("Tresor-Regeln", res["prompt"])
        self.assertIn("# Plan A", res["prompt"])
        self.assertEqual(res["project"], "Projekte/Plan A")
        self.assertFalse(res["project_exists"])
        self.assertEqual(res["sources"], [{"path": "CLAUDE.md", "found": True, "cut": False},
                                          {"path": "Projekte/Plan A/STATUS.md", "found": False, "cut": False}])
        st, _ = self.c.json("POST", f"/api/v/{self.v.id}/plan/prompt?id=Plan%20A", {"profile": "gibtsnicht"})
        self.assertEqual(st, 404)

    def test_handoff_route(self):
        url = f"/api/v/{self.v.id}/plan/handoff?id=Plan%20A"
        st, res = self.c.json("POST", url, {"prompt": "Los", "target": "vault"})
        self.assertEqual(st, 200)
        self.assertEqual(res["folder"], str(self.root.resolve()))  # macOS: /var → /private/var
        opened = [a for a, _ in self.sec.calls if a[0] == "/usr/bin/open"]
        self.assertEqual(len(opened), 1)
        st, _ = self.c.json("POST", url, {"prompt": "Los", "target": "project"})
        self.assertEqual(st, 404)

    def test_handoff_route_creates_backup(self):
        from thebrain import backup
        url = f"/api/v/{self.v.id}/plan/handoff?id=Plan%20A"
        st, res = self.c.json("POST", url, {"prompt": "Los", "target": "vault"})
        self.assertEqual(st, 200, res)
        bs = backup.list_backups(self.home, self.v.id)
        self.assertEqual(len(bs), 1)
        self.assertIn("vor Übergabe", bs[0]["reason"])
        self.assertIn("Plan A", bs[0]["reason"])
        self.assertEqual(res["backup"], bs[0]["id"])

    def test_handoff_too_large_asks(self):
        from thebrain import api, backup
        old = backup.LIMITS
        backup.LIMITS = (1, 1)
        self.addCleanup(setattr, backup, "LIMITS", old)
        url = f"/api/v/{self.v.id}/plan/handoff?id=Plan%20A"
        st, res = self.c.json("POST", url, {"prompt": "Los", "target": "vault"})
        self.assertEqual(st, 200)
        self.assertEqual(res["ask"], "too_large")
        self.assertGreaterEqual(res["count"], 2)
        self.assertEqual([a for a, _ in self.sec.calls if a[0] == "/usr/bin/open"], [])  # kein Terminal
        self.assertEqual(backup.list_backups(self.home, self.v.id), [])

    def test_handoff_skip_backup(self):
        from thebrain import backup
        url = f"/api/v/{self.v.id}/plan/handoff?id=Plan%20A"
        st, res = self.c.json("POST", url, {"prompt": "Los", "target": "vault", "skip_backup": True})
        self.assertEqual(st, 200)
        self.assertNotIn("backup", res)
        self.assertEqual(backup.list_backups(self.home, self.v.id), [])
        # Sicherung in den Einstellungen aus: auch keine
        config.update_vault(self.home, self.v.id, backup=False)
        st, res = self.c.json("POST", url, {"prompt": "Los", "target": "vault"})
        self.assertEqual(backup.list_backups(self.home, self.v.id), [])

    def test_handoff_finds_project_with_other_name(self):
        # Abnahme A12: Projektordner mit anderem Namen als die Planung wird gemerkt
        base = f"/api/v/{self.v.id}/plan"
        st, res = self.c.json("POST", f"{base}/project?id=Plan%20A", {"name": "Mein Projekt", "skills": []})
        self.assertEqual(st, 200, res)
        st, res = self.c.json("POST", f"{base}/prompt?id=Plan%20A", {"profile": "umsetzung"})
        self.assertEqual((res["project"], res["project_exists"]), ("Projekte/Mein Projekt", True))
        self.assertIn({"path": "Projekte/Mein Projekt/STATUS.md", "found": True, "cut": False}, res["sources"])
        st, res = self.c.json("POST", f"{base}/handoff?id=Plan%20A", {"prompt": "Los", "target": "project"})
        self.assertEqual(st, 200, res)
        self.assertEqual(res["folder"], str((self.root / "Projekte" / "Mein Projekt").resolve()))
        # Ordner weg (z. B. umbenannt): wieder der Name aus dem Titel, kein Fehler
        (self.root / "Projekte" / "Mein Projekt").rename(self.root / "Projekte" / "Anders")
        st, res = self.c.json("POST", f"{base}/prompt?id=Plan%20A", {"profile": "umsetzung"})
        self.assertEqual((res["project"], res["project_exists"]), ("Projekte/Plan A", False))
        self.assertFalse((self.root / "Projekte" / "Anders" / ".thebrain").exists())  # nichts im Tresor gemerkt

    def test_settings_key_and_sharpen(self):
        st, s = self.c.json("GET", "/api/prompt")
        self.assertEqual((st, s["key"], len(s["profiles"])), (200, False, 3))
        st, _ = self.c.json("POST", "/api/claude/sharpen", {"prompt": "x"})
        self.assertEqual(st, 409)  # noch kein Schlüssel
        st, s = self.c.json("PUT", "/api/claude/key", {"key": KEY})
        self.assertEqual((st, s), (200, {"key": True}))
        st, s = self.c.json("GET", "/api/prompt")
        self.assertNotIn(KEY, json.dumps(s))
        st, res = self.c.json("POST", "/api/claude/sharpen", {"prompt": "Entwurf"})
        self.assertEqual((st, res["text"]), (200, "Geschärft\n"))
        self.assertEqual(self.requests[0].get_header("X-api-key"), KEY)
        self.assertNotIn(KEY, json.dumps(res))
        st, s = self.c.json("PUT", "/api/prompt", {"model": "claude-sonnet-5-5"})
        self.assertEqual(s["model"], "claude-sonnet-5-5")
        st, s = self.c.json("DELETE", "/api/claude/key")
        self.assertEqual(s, {"key": False})
        st, _ = self.c.json("PUT", "/api/claude/key", {"key": "zu kurz"})
        self.assertEqual(st, 400)
        # Nichts vom Schlüssel in den App-Daten
        for p in self.home.rglob("*"):
            if p.is_file():
                self.assertNotIn(KEY.encode(), p.read_bytes(), p)
        log = self.home / "thebrain.log"
        self.assertFalse(log.exists() and KEY in log.read_text(encoding="utf-8"))


if __name__ == "__main__":
    unittest.main()
