"""Prompt-Generator: aus einer Planung und einem Profil einen gegliederten Prompt bauen.

Profile liegen in den App-Daten (profiles.json) und gelten für alle Tresore.
Die Übergabe an Claude Code läuft über eine .command-Datei, die das Terminal ausführt.
"""
import json
import os
import re
import secrets
import shlex
from pathlib import Path

from . import vaultwrite as vw
from .plans import serialize

SECTIONS = ("Ziel", "Kontext", "Aufgabe", "Grenzen", "Fertig, wenn …", "Offene Punkte")
_SECTION_KEYS = (("ziel", 0), ("kontext", 1), ("hintergrund", 1), ("aufgabe", 2), ("auftrag", 2),
                 ("grenzen", 3), ("rahmen", 3), ("fertig", 4), ("abnahme", 4), ("offen", 5))
SOURCE_MAX = 20_000        # Zeichen je Quelle
PROMPT_MAX = 300_000       # Zeichen für den ganzen Prompt (Übergabe und API)
MAX_PROFILES = 50
MAX_SOURCES = 20
TEXT_MAX = 10_000
NAME_MAX = 80
DEFAULT_MODEL = "claude-opus-5-5"
_MODEL = re.compile(r"^claude-[a-z0-9.\-]{1,60}$")
_ID = re.compile(r"^[a-z0-9-]{1,40}$")
PROFILE_FIELDS = ("intro", "limits", "done", "outro")
HANDOFF_KEEP = 10


class HandoffError(Exception):
    """Das Terminal ließ sich nicht öffnen."""

DEFAULT_PROFILES = [
    {"id": "umsetzung", "name": "Claude Code – Umsetzung",
     "intro": "Du arbeitest in diesem Ordner als Entwickler. Lies zuerst die genannten Dateien, "
              "plane kurz und setze dann die Aufgabe Schritt für Schritt um.",
     "limits": "Frag nach, wenn etwas unklar ist, statt zu raten.\n"
               "Keine Zugangsdaten in Dateien oder Commits.\n"
               "Ändere nur, was für die Aufgabe nötig ist.",
     "done": "Alle Tests laufen grün.\nDie Änderungen sind kurz beschrieben.",
     "sources": ["CLAUDE.md", "{projekt}/STATUS.md"],
     "outro": "Melde am Ende kurz: was erledigt ist, was abweicht, was offen bleibt."},
    {"id": "planung", "name": "Claude – Planung",
     "intro": "Hilf mir, das folgende Vorhaben zu planen. Noch nichts umsetzen.",
     "limits": "Stelle zuerst Rückfragen, wenn wichtige Angaben fehlen.\n"
               "Schlage höchstens drei Wege vor und empfiehl einen.",
     "done": "Es gibt einen Plan mit Schritten, Risiken und offenen Fragen.",
     "sources": ["CLAUDE.md"],
     "outro": ""},
    {"id": "kurz", "name": "Kurz",
     "intro": "", "limits": "", "done": "", "sources": [], "outro": ""},
]


# --- Profile ----------------------------------------------------------------------------
def _file(home) -> Path:
    return Path(home) / "profiles.json"


def _text(v, field: str, limit: int = TEXT_MAX) -> str:
    if v is None:
        return ""
    if isinstance(v, list):
        v = "\n".join(str(x) for x in v)
    if not isinstance(v, str) or len(v) > limit or "\x00" in v:
        raise ValueError(f"Ungültiges Feld „{field}“.")
    return v.replace("\r\n", "\n").strip()


def check_source(s) -> str:
    if not isinstance(s, str):
        raise ValueError("Ungültige Quelle.")
    s = s.strip().rstrip("/")
    vw.check_rel(s.replace("{projekt}", "x"))
    return s


def check_profiles(profiles) -> list:
    """Prüft Profile aus der Oberfläche. Fehlende oder doppelte Kennungen werden vergeben."""
    if not isinstance(profiles, list) or not 1 <= len(profiles) <= MAX_PROFILES:
        raise ValueError(f"Es braucht 1 bis {MAX_PROFILES} Profile.")
    out, ids = [], set()
    for p in profiles:
        if not isinstance(p, dict):
            raise ValueError("Ungültiges Profil.")
        name = _text(p.get("name"), "Name", NAME_MAX)
        if not name:
            raise ValueError("Jedes Profil braucht einen Namen.")
        pid = p.get("id") if isinstance(p.get("id"), str) and _ID.match(p.get("id", "")) else ""
        if not pid or pid in ids:
            pid = "p-" + secrets.token_hex(4)
        ids.add(pid)
        sources = p.get("sources") or []
        if isinstance(sources, str):
            sources = [x for x in sources.splitlines() if x.strip()]
        if not isinstance(sources, list) or len(sources) > MAX_SOURCES:
            raise ValueError(f"Höchstens {MAX_SOURCES} Quellen je Profil.")
        item = {"id": pid, "name": name, "sources": [check_source(s) for s in sources if str(s).strip()]}
        for f in PROFILE_FIELDS:
            item[f] = _text(p.get(f), f)
        out.append(item)
    return out


def check_model(m) -> str:
    if not isinstance(m, str) or not _MODEL.match(m):
        raise ValueError("Ungültiger Modellname.")
    return m


def load_settings(home) -> dict:
    """{"profiles": [...], "model": str}. Kaputte oder fehlende Datei: Startprofile."""
    f = _file(home)
    try:
        data = json.loads(f.read_text(encoding="utf-8"))
        profiles = check_profiles(data.get("profiles"))
        model = check_model(data.get("model", DEFAULT_MODEL))
    except (OSError, ValueError, AttributeError):
        return {"profiles": [dict(p) for p in DEFAULT_PROFILES], "model": DEFAULT_MODEL}
    return {"profiles": profiles, "model": model}


def save_settings(home, data) -> dict:
    if not isinstance(data, dict):
        raise ValueError("Ungültige Anfrage.")
    current = load_settings(home)
    profiles = check_profiles(data["profiles"]) if "profiles" in data else current["profiles"]
    model = check_model(data["model"]) if "model" in data else current["model"]
    out = {"profiles": profiles, "model": model}
    f = _file(home)
    f.parent.mkdir(parents=True, exist_ok=True)
    tmp = f.with_name(f.name + ".tmp")
    tmp.write_text(json.dumps(out, ensure_ascii=False, indent=2), encoding="utf-8")
    os.replace(tmp, f)
    return out


def find_profile(settings: dict, profile_id) -> dict:
    for p in settings["profiles"]:
        if p["id"] == profile_id:
            return p
    if profile_id in (None, ""):
        return settings["profiles"][0]
    raise LookupError("Profil nicht gefunden.")


# --- Quellen ----------------------------------------------------------------------------
def read_sources(root: Path, sources: list, project: str) -> list:
    """[{"path", "found", "cut", "text"}]; liest nur reguläre Dateien im Tresor."""
    out = []
    for s in sources:
        rel = s.replace("{projekt}", project)
        item = {"path": rel, "found": False, "cut": False, "text": ""}
        try:
            p = vw.target(root, rel)
            if p.is_file() and not p.is_symlink():
                with open(p, "r", encoding="utf-8", errors="replace") as fh:
                    text = fh.read(SOURCE_MAX + 1)
                item["found"] = True
                if len(text) > SOURCE_MAX:
                    item["cut"] = True
                    text = text[:SOURCE_MAX]
                item["text"] = text
        except (OSError, ValueError):
            pass
        out.append(item)
    return out


# --- Prompt bauen -----------------------------------------------------------------------
def section_of(heading: str):
    key = re.sub(r"[^a-zäöüß ]", "", heading.lower()).strip()
    for word, idx in _SECTION_KEYS:
        if key.startswith(word):
            return idx
    return None


def _fence(text: str) -> str:
    longest = max((len(m) for m in re.findall(r"`{3,}", text)), default=0)
    return "`" * max(3, longest + 1)


def _lines(text: str) -> list:
    return [ln.strip().lstrip("-•* ").strip() for ln in text.splitlines() if ln.strip()]


def build_prompt(blocks: list, profile: dict, sources: list = (), title: str = "", image_path=None) -> str:
    """Baut den Prompt mit den sechs Abschnitten in fester Reihenfolge.

    Unbekannte Überschriften (Ebene 1–2) wandern mit ihrem Inhalt in „Kontext“.
    Bilder erscheinen als Pfad (image_path wandelt den Verweis der Planung in einen Pfad um).
    """
    parts = [[] for _ in SECTIONS]
    current = 1
    for b in blocks:
        t = b.get("type")
        if t == "heading":
            idx = section_of(b.get("text", ""))
            if idx is not None:
                current = idx
                continue
            if b.get("level", 2) <= 2:
                current = 1
            parts[current].append("### " + " ".join(b.get("text", "").split()))
        elif t == "image":
            src = b.get("src", "")
            path = image_path(src) if image_path else src
            alt = b.get("alt", "").strip() or "Bild"
            parts[current].append(f"{alt}: {path}")
        elif t == "text":
            if b.get("text", "").strip():
                parts[current].append(b["text"].strip("\n"))
        elif t in ("table", "code"):
            parts[current].append(serialize([b]).strip("\n"))
    for line in _lines(profile.get("limits", "")):
        parts[3].append("- " + line)
    for line in _lines(profile.get("done", "")):
        parts[4].append("- " + line)
    src_parts = []
    for s in sources:
        if not s["found"]:
            src_parts.append(f"Datei `{s['path']}`: nicht gefunden.")
            continue
        fence = _fence(s["text"])
        note = " (gekürzt)" if s["cut"] else ""
        src_parts.append(f"Datei `{s['path']}`{note}:\n{fence}\n{s['text'].rstrip()}\n{fence}")
    if src_parts:
        parts[1].append("#### Dateien aus dem Tresor\n\n" + "\n\n".join(src_parts))

    out = []
    intro = profile.get("intro", "").strip()
    if intro:
        out.append(intro)
    if title.strip():
        out.append("# " + " ".join(title.split()))
    for name, items in zip(SECTIONS, parts):
        if items:
            out.append(f"## {name}\n\n" + "\n\n".join(items))
    outro = profile.get("outro", "").strip()
    if outro:
        out.append(outro)
    text = "\n\n".join(out).strip() + "\n"
    if text.startswith("-"):
        text = "Auftrag:\n\n" + text  # nie als Option der Kommandozeile lesbar
    if len(text) > PROMPT_MAX:
        text = text[:PROMPT_MAX] + "\n\n… (gekürzt)\n"
    return text


# --- Übergabe an Claude Code ------------------------------------------------------------
def _script(folder: str, comment: str, run_line: str, missing: str = "") -> str:
    f = shlex.quote(str(folder))
    return ("#!/bin/zsh -l\n"
            f"# Von The Brain 2.0 erzeugt: {comment}\n"
            'export PATH="$HOME/.local/bin:/opt/homebrew/bin:/usr/local/bin:$PATH"\n'
            f"cd -- {f} || {{ echo 'Ordner nicht gefunden.'; exit 1; }}\n"
            "if ! command -v claude >/dev/null 2>&1; then\n"
            "  [ -f \"$HOME/.zshrc\" ] && source \"$HOME/.zshrc\" >/dev/null 2>&1\n"
            "fi\n"
            "if ! command -v claude >/dev/null 2>&1; then\n"
            "  echo 'Claude Code (Befehl „claude“) wurde nicht gefunden.'\n"
            f"{missing}"
            "  exit 1\n"
            "fi\n"
            f"{run_line}\n")


def handoff_command(folder: str, prompt_file: str) -> str:
    """Inhalt der .command-Datei. Ordner und Datei sind sicher in Anführungszeichen."""
    p = shlex.quote(str(prompt_file))
    return _script(folder, "startet Claude Code mit dem Prompt aus der Vorplanung.", f'exec claude "$(cat -- {p})"',
                   f"  echo 'Der Prompt liegt hier:' {p}\n")


def resume_command(folder: str, session: str) -> str:
    """Setzt einen Hintergrund-Lauf im Terminal fort (K7). Die Sitzung besteht nur aus Buchstaben, Ziffern, '-'."""
    if not isinstance(session, str) or not re.match(r"^[A-Za-z0-9][A-Za-z0-9-]{0,99}$", session):
        raise ValueError("Ungültige Sitzung.")
    return _script(folder, "setzt einen Hintergrund-Lauf von Claude Code fort.", f"exec claude --resume {session}")


def _cleanup(folder: Path, keep: int = HANDOFF_KEEP) -> None:
    files = sorted(folder.glob("uebergabe-*"), key=lambda p: p.stat().st_mtime, reverse=True)
    for p in files[keep * 2:]:
        try:
            p.unlink()
        except OSError:
            pass


def handoff(home, folder: Path, prompt: str, runner, before=None) -> dict:
    """Schreibt Prompt und .command-Datei in die App-Daten und lässt das Terminal sie ausführen.

    before(): läuft vor allem anderen (Sicherung); wirft es, öffnet sich kein Terminal.
    """
    if not isinstance(prompt, str) or not prompt.strip() or len(prompt) > PROMPT_MAX + 100:
        raise ValueError("Der Prompt ist leer oder zu lang.")
    folder = Path(folder)
    if not folder.is_dir():
        raise FileNotFoundError("Ordner nicht gefunden.")
    extra = before() if before else None
    out = Path(home) / "uebergabe"
    out.mkdir(parents=True, exist_ok=True)
    os.chmod(out, 0o700)
    tag = secrets.token_hex(4)
    pf = out / f"uebergabe-{tag}.md"
    cf = out / f"uebergabe-{tag}.command"
    pf.write_text(prompt, encoding="utf-8")
    cf.write_text(handoff_command(str(folder.absolute()), str(pf.absolute())), encoding="utf-8")
    os.chmod(pf, 0o600)
    os.chmod(cf, 0o700)
    runner(["/usr/bin/open", "-a", "Terminal", str(cf.absolute())])
    _cleanup(out)
    res = {"ok": True, "folder": str(folder.absolute())}
    if isinstance(extra, dict):
        res.update(extra)
    return res


def resume_handoff(home, folder: Path, session: str, runner) -> dict:
    """Schreibt eine .command-Datei, die die Sitzung im Terminal fortsetzt, und öffnet sie."""
    folder = Path(folder)
    if not folder.is_dir():
        raise FileNotFoundError("Ordner nicht gefunden.")
    script = resume_command(str(folder.absolute()), session)
    out = Path(home) / "uebergabe"
    out.mkdir(parents=True, exist_ok=True)
    os.chmod(out, 0o700)
    cf = out / f"uebergabe-{secrets.token_hex(4)}.command"
    cf.write_text(script, encoding="utf-8")
    os.chmod(cf, 0o700)
    runner(["/usr/bin/open", "-a", "Terminal", str(cf.absolute())])
    _cleanup(out)
    return {"ok": True, "folder": str(folder.absolute())}
