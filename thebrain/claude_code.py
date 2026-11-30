"""Claude Code finden und aufrufen (Baustein für „Eintrag einarbeiten“ und Hintergrund-Läufe).

Regeln:
- Der Auftrag geht immer über die Standardeingabe, nie über die Befehlszeile (dort wäre er für andere
  Programme sichtbar und in der Länge begrenzt).
- Claude Code läuft in einer eigenen Prozessgruppe; Abbrechen beendet die ganze Gruppe.
- Die Umgebung enthält kein THEBRAIN_TOKEN. PATH wird um die üblichen Orte ergänzt (Apps vom Dock haben
  nicht den PATH des Terminals).
- Nie --bare (dann gilt die Abo-Anmeldung nicht), nie --dangerously-skip-permissions.

Geprüft mit Claude Code 2.1.332: --output-format json liefert ein Objekt mit "structured_output" (bei
--json-schema), "result", "is_error", "session_id", "permission_denials". stream-json liefert Zeilen mit
type "system" (subtype "init" mit "permissionMode"), "assistant" (Inhalte "text", "tool_use"), "user"
("tool_result") und "result"; dazu weitere Arten, die hier übersprungen werden.
"""
import json
import os
import re
import signal
import subprocess
from pathlib import Path

DEFAULT_PATHS = ("~/.local/bin/claude", "/opt/homebrew/bin/claude", "/usr/local/bin/claude")
EXTRA_PATH = ("~/.local/bin", "/opt/homebrew/bin", "/usr/local/bin", "/usr/bin", "/bin")
LOGIN_SHELL = ("/bin/zsh", "-lc", "command -v claude")
SECRET_ENV = ("THEBRAIN_TOKEN",)
KILL_GRACE = 5.0
OUTPUT_MAX = 8 * 1024 * 1024
_VERSION = re.compile(r"(\d+\.\d+\.\d+)")


class ClaudeCodeError(Exception):
    pass


def _executable(p: str) -> bool:
    return bool(p) and os.path.isabs(p) and os.path.isfile(p) and os.access(p, os.X_OK)


def default_runner(args, input_text=None, timeout=15):
    try:
        r = subprocess.run(args, input=input_text, capture_output=True, text=True, timeout=timeout,
                           stdin=None if input_text is not None else subprocess.DEVNULL)
    except (OSError, subprocess.SubprocessError):
        return 127, ""
    return r.returncode, r.stdout


def find_claude(settings: dict, which=_executable, runner=default_runner, expand=os.path.expanduser):
    """Pfad zu claude nach V1: Einstellung, gemerkter Fund, übliche Orte, zuletzt die Anmelde-Shell. Sonst None."""
    own = (settings or {}).get("claude_path") or ""
    if own:
        p = expand(own)
        return p if which(p) else None  # eigener Pfad gilt allein: kein stilles Ausweichen
    found = (settings or {}).get("claude_found") or ""
    candidates = ([expand(found)] if found else []) + [expand(p) for p in DEFAULT_PATHS]
    for p in candidates:
        if which(p):
            return p
    code, out = runner(list(LOGIN_SHELL), None)
    if code == 0:
        for line in (out or "").splitlines():
            line = line.strip()
            if which(line):
                return line
    return None


def version(path: str, runner=default_runner) -> str:
    """Versionsnummer wie „2.1.332“ oder "" (nicht ermittelbar)."""
    code, out = runner([path, "--version"], None)
    m = _VERSION.search(out or "") if code == 0 else None
    return m.group(1) if m else ""


def child_env(path: str, env=None) -> dict:
    """Umgebung für Claude Code: ohne Zugangsdaten der App, PATH ergänzt."""
    env = dict(os.environ if env is None else env)
    for k in SECRET_ENV:
        env.pop(k, None)
    parts = [str(Path(path).parent)] if path else []
    parts += [os.path.expanduser(p) for p in EXTRA_PATH]
    parts += [p for p in env.get("PATH", "").split(os.pathsep) if p]
    seen, clean = set(), []
    for p in parts:
        if p not in seen:
            seen.add(p)
            clean.append(p)
    env["PATH"] = os.pathsep.join(clean)
    return env


def _popen(path, cwd, args, popen, env=None):
    if not _executable(path) and popen is subprocess.Popen:
        raise ClaudeCodeError("Claude Code wurde nicht gefunden.")
    try:
        return popen([path, "-p", *args], cwd=str(cwd), stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                     stderr=subprocess.PIPE, start_new_session=True, env=child_env(path, env))
    except OSError as e:
        raise ClaudeCodeError(f"Claude Code ließ sich nicht starten: {e.strerror or e}") from None


def kill_group(proc, grace: float = KILL_GRACE) -> None:
    """SIGTERM an die ganze Prozessgruppe, nach grace Sekunden SIGKILL. Wartet mit wait().

    Die Gruppe hat die Kennung des gestarteten Prozesses (start_new_session); so werden auch Kinder erreicht,
    wenn der Hauptprozess schon beendet ist."""
    own = os.getpgid(0)
    group = proc.pid if proc.pid != own else None

    def signal_group(sig):
        if group is None:
            return
        try:
            os.killpg(group, sig)
        except (ProcessLookupError, PermissionError):
            pass
    signal_group(signal.SIGTERM)
    if group is None:
        try:
            proc.terminate()
        except OSError:
            pass
    try:
        proc.wait(timeout=grace)
    except subprocess.TimeoutExpired:
        pass
    signal_group(signal.SIGKILL)  # auch Kinder, die SIGTERM überlebt haben
    try:
        proc.kill()
    except OSError:
        pass
    proc.wait()
    close_pipes(proc)


def stop_group(proc, grace: float = KILL_GRACE) -> None:
    """Wie kill_group, aber ohne zu warten (für einen anderen Faden, der den Prozess liest):
    SIGTERM an die Gruppe sofort, SIGKILL nach grace Sekunden, falls dann noch jemand lebt."""
    import threading
    if proc.pid == os.getpgid(0):
        return

    def send(sig):
        try:
            os.killpg(proc.pid, sig)
        except (ProcessLookupError, PermissionError):
            pass
    send(signal.SIGTERM)
    t = threading.Timer(grace, send, args=(signal.SIGKILL,))
    t.daemon = True
    t.start()


def close_pipes(proc) -> None:
    for f in (proc.stdin, proc.stdout, proc.stderr):
        try:
            if f:
                f.close()
        except OSError:
            pass


def _short(text, limit=300) -> str:
    text = " ".join(str(text or "").split())
    return text[:limit]


def run_json(path: str, cwd, prompt: str, args: list, timeout: float, popen=subprocess.Popen, on_start=None,
             env=None) -> dict:
    """Startet `claude -p <args>` mit dem Auftrag über die Standardeingabe und liefert das Ergebnis-Objekt
    von --output-format json. on_start(proc) bekommt den Prozess (zum Abbrechen von außen)."""
    proc = _popen(path, cwd, args, popen, env)
    if on_start:
        on_start(proc)
    try:
        out, err = proc.communicate(prompt.encode("utf-8"), timeout=timeout)
    except subprocess.TimeoutExpired:
        kill_group(proc)
        raise ClaudeCodeError("Claude Code hat zu lange gebraucht und wurde abgebrochen.") from None
    except BaseException:
        kill_group(proc)
        raise
    close_pipes(proc)
    if proc.returncode is not None and proc.returncode < 0:
        raise ClaudeCodeError("Claude Code wurde abgebrochen.")
    try:
        data = json.loads(out[:OUTPUT_MAX].decode("utf-8", errors="replace") or "null")
    except ValueError:
        data = None
    if not isinstance(data, dict):
        detail = _short(err.decode("utf-8", errors="replace")) if err else ""
        raise ClaudeCodeError("Claude Code hat keine lesbare Antwort geliefert." + (f" ({detail})" if detail else ""))
    if data.get("is_error") or proc.returncode not in (0, None) and "structured_output" not in data:
        raise ClaudeCodeError("Claude Code meldet einen Fehler: " + (_short(data.get("result")) or "unbekannt"))
    return data


def start_stream(path: str, cwd, prompt: str, args: list, popen=subprocess.Popen, env=None):
    """Startet `claude -p <args>` (stream-json), schreibt den Auftrag in die Standardeingabe und schließt sie.
    Liefert den Prozess; die Ereignisse kommen zeilenweise aus proc.stdout."""
    proc = _popen(path, cwd, args, popen, env)
    try:
        proc.stdin.write(prompt.encode("utf-8"))
        proc.stdin.close()
    except (BrokenPipeError, OSError):
        pass
    return proc


def _target(name: str, inp: dict) -> str:
    if not isinstance(inp, dict):
        return ""
    for k in ("file_path", "path", "notebook_path", "pattern", "command", "url"):
        v = inp.get(k)
        if isinstance(v, str) and v:
            return _short(v, 200)
    return ""


def parse_event(line) -> list:
    """Wandelt eine Zeile von stream-json in vereinfachte Ereignisse um (Liste, oft leer).

    {"kind": "init", "session", "mode", "model"}
    {"kind": "text", "text"}
    {"kind": "tool", "name", "target"}
    {"kind": "result", "session", "duration_ms", "cost", "text", "error", "denials": [{"tool", "target"}]}
    Unbekannte oder kaputte Zeilen werden übersprungen.
    """
    if isinstance(line, bytes):
        line = line.decode("utf-8", errors="replace")
    try:
        d = json.loads(line)
    except (ValueError, TypeError):
        return []
    if not isinstance(d, dict):
        return []
    t = d.get("type")
    if t == "system" and d.get("subtype") == "init":
        return [{"kind": "init", "session": str(d.get("session_id") or ""), "mode": str(d.get("permissionMode") or ""),
                 "model": str(d.get("model") or "")}]
    if t == "assistant":
        msg = d.get("message") if isinstance(d.get("message"), dict) else {}
        out = []
        for c in msg.get("content") or []:
            if not isinstance(c, dict):
                continue
            if c.get("type") == "text" and isinstance(c.get("text"), str) and c["text"].strip():
                out.append({"kind": "text", "text": c["text"][:20000]})
            elif c.get("type") == "tool_use":
                name = str(c.get("name") or "")[:80]
                out.append({"kind": "tool", "name": name, "target": _target(name, c.get("input"))})
        return out
    if t == "result":
        denials = []
        for x in d.get("permission_denials") or []:
            if isinstance(x, dict):
                name = str(x.get("tool_name") or "")[:80]
                denials.append({"tool": name, "target": _target(name, x.get("tool_input"))})
        cost = d.get("total_cost_usd")
        return [{"kind": "result", "session": str(d.get("session_id") or ""),
                 "duration_ms": d.get("duration_ms") if isinstance(d.get("duration_ms"), (int, float)) else None,
                 "cost": cost if isinstance(cost, (int, float)) else None,
                 "text": str(d.get("result") or "")[:50000], "error": bool(d.get("is_error")),
                 "denials": denials[:200]}]
    return []
