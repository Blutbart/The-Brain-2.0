"""Eintrag in eine Notiz einarbeiten: KI schlägt nur Einfügungen vor, der Mensch übernimmt.

Regeln (Stufe 6, E5, V4–V10):
- Die KI liefert nur „nach Zeile N einfügen“. Bestehende Zeilen bleiben garantiert gleich: der Kern baut den
  neuen Text selbst und fügt nur ein (Zeilenenden und BOM bleiben). In den Kopf (zwischen ---) wird nie eingefügt.
- Der Vorschlag liegt 30 Minuten im Speicher des Kerns. Die Oberfläche schickt beim Übernehmen nur Kennung und
  Fingerabdruck, nie den Text.
- Geschrieben wird nur über vaultwrite.replace_file mit dem Fingerabdruck vom Zeitpunkt des Vorschlags,
  vorher eine Einzelsicherung.
- „Jetzt“ kommt als Uhr von außen (clock() → datetime).
"""
import difflib
import json
import re
import secrets
import threading
import unicodedata
from pathlib import Path

from . import backup
from . import vaultwrite as vw
from .worddiff import add_word_ranges

NOTE_MAX = 100 * 1024
ENTRY_MAX = 10_000
RULES_MAX = 20 * 1024
INSERT_MAX = 5
INSERT_TEXT_MAX = 20_000
PROPOSAL_TTL = 30 * 60
PROPOSALS_MAX = 50
RULE_FILES = ("CLAUDE.md", "AGENTS.md")
BOM = b"\xef\xbb\xbf"

SCHEMA = {
    "type": "object",
    "properties": {
        "einfuegungen": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {"nach_zeile": {"type": "integer"}, "text": {"type": "string"}},
                "required": ["nach_zeile", "text"],
                "additionalProperties": False,
            },
        },
        "hinweis": {"type": "string"},
        "aufnahme": {  # Stufe 8b: Einschätzung nach der Aufnahmeregel des Tresors (nur ein Hinweis)
            "type": "object",
            "properties": {"passt": {"type": "boolean"}, "grund": {"type": "string"}},
            "required": ["passt", "grund"],
            "additionalProperties": False,
        },
    },
    "required": ["einfuegungen", "hinweis"],
    "additionalProperties": False,
}

SYSTEM = (
    "Du arbeitest einen kurzen Eintrag in eine bestehende Markdown-Notiz ein. Du darfst nur einfügen: "
    "bestehende Zeilen bleiben unverändert, du löschst und änderst nichts. Wähle die passende Stelle "
    "(z. B. unter der passenden Überschrift oder am Ende einer Liste) und passe nur die Form des Eintrags an "
    "die Notiz an (Liste, Absatz, Aufgabe). Erfinde keine Inhalte. Höchstens 5 Einfügungen, meist genügt eine. "
    "Antworte nur mit JSON nach dem Schema: {\"einfuegungen\": [{\"nach_zeile\": N, \"text\": \"…\"}], "
    "\"hinweis\": \"kurze Begründung auf Deutsch\"}. nach_zeile ist die Zeilennummer, nach der eingefügt wird; "
    "0 heißt ganz oben (nach dem Kopfbereich)."
)
INTAKE_SYSTEM = (
    " Steht im Auftrag eine Aufnahmeregel, prüfe den Eintrag dagegen und antworte zusätzlich mit "
    "\"aufnahme\": {\"passt\": true/false, \"grund\": \"ein kurzer Satz\"}. Schlage die Einfügung trotzdem vor; "
    "der Mensch entscheidet."
)
INTAKE_MAX = 4000
_ATX = re.compile(r"^(#{1,6})[ \t]+(.+?)[ \t#]*$")


class EntryError(Exception):
    """Ungültige Antwort der KI oder ungültige Eingabe. Es wurde nichts geändert."""


class ProposalGone(Exception):
    """Der Vorschlag ist abgelaufen oder unbekannt."""


# --- Regeln und Auftrag ------------------------------------------------------------------
def rules_for(root, rel: str) -> list:
    """Nächstgelegene CLAUDE.md und AGENTS.md vom Ordner der Notiz aufwärts bis zur Tresor-Wurzel.
    [(Pfad im Tresor, Text)], je höchstens RULES_MAX Bytes, Verknüpfungen werden übergangen."""
    root = Path(root)
    parts = vw.check_rel(rel).split("/")[:-1]
    out = []
    for name in RULE_FILES:
        for k in range(len(parts), -1, -1):
            folder = "/".join(parts[:k])
            path = f"{folder}/{name}" if folder else name
            try:
                p = vw.target(root, path)
            except (ValueError, FileNotFoundError):
                continue
            if p.is_file() and not p.is_symlink():
                try:
                    with open(p, "rb") as f:
                        data = f.read(RULES_MAX)
                except OSError:
                    continue
                out.append((path, data.decode("utf-8", errors="replace")))
                break
    return out


def intake_section(rules: list, heading: str):
    """Stufe 8b (9): Abschnitt der Aufnahmeregel aus den Regel-Dateien (erste Fundstelle, nächstgelegene zuerst).
    Überschrift enthält `heading` (ohne Groß/Klein). Rückgabe: {path, heading, text} oder None."""
    want = unicodedata.normalize("NFC", heading or "").strip().casefold()
    if not want:
        return None
    for path, text in rules:
        lines = text.replace("\r\n", "\n").split("\n")
        in_code = False
        for i, ln in enumerate(lines):
            if ln.lstrip().startswith(("```", "~~~")):
                in_code = not in_code
            m = None if in_code else _ATX.match(ln)
            if not m or want not in unicodedata.normalize("NFC", m.group(2)).casefold():
                continue
            level, body, code = len(m.group(1)), [], False
            for nxt in lines[i + 1:]:
                if nxt.lstrip().startswith(("```", "~~~")):
                    code = not code
                n2 = None if code else _ATX.match(nxt)
                if n2 and len(n2.group(1)) <= level:
                    break
                body.append(nxt)
            content = "\n".join(body).strip()
            if content:
                return {"path": path, "heading": m.group(2).strip(), "text": content[:INTAKE_MAX]}
    return None


def _decode(raw: bytes):
    bom = BOM if raw.startswith(BOM) else b""
    try:
        text = raw[len(bom):].decode("utf-8")
    except UnicodeDecodeError:
        raise EntryError("Die Notiz ist nicht in UTF-8 gespeichert.") from None
    return bom, text


def header_lines(lines: list) -> int:
    """Zahl der Zeilen des Kopfbereichs (mit beiden ---), 0 ohne Kopf."""
    if lines and lines[0].rstrip("\r\n").rstrip() == "---":
        for i in range(1, len(lines)):
            if lines[i].rstrip("\r\n").rstrip() in ("---", "..."):
                return i + 1
    return 0


def check_entry(entry) -> str:
    if not isinstance(entry, str) or not entry.strip():
        raise EntryError("Bitte einen Eintrag schreiben.")
    if len(entry) > ENTRY_MAX or "\x00" in entry:
        raise EntryError(f"Der Eintrag ist zu lang (höchstens {ENTRY_MAX:,} Zeichen).".replace(",", "."))
    return entry.replace("\r\n", "\n").strip()


def with_time_prefix(entry: str, when) -> str:
    return f"{when.strftime('%H:%M')} – {entry}"


def build_request(note_text: str, entry: str, rules: list, intake=None) -> str:
    """Auftrag an die KI: Regeln des Tresors, (Stufe 8b) Aufnahmeregel, Notiz mit Zeilennummern, Eintrag."""
    lines = note_text.splitlines()
    head = header_lines(note_text.splitlines(keepends=True))
    parts = []
    for path, text in rules:
        parts.append(f"## Regeln aus {path}\n\n{text.strip()}")
    if intake:
        parts.append(f"## Aufnahmeregel (aus {intake['path']}, „{intake['heading']}“)\n\n{intake['text']}\n\n"
                     "Prüfe, ob der Eintrag danach ins Brain gehört, und sag es im Feld „aufnahme“.")
    numbered = "\n".join(f"{i:>4}| {ln}" for i, ln in enumerate(lines, 1))
    info = (f"Die Zeilen 1 bis {head} sind der Kopfbereich (zwischen ---): dort nicht einfügen, "
            f"also nach_zeile 0 oder mindestens {head}.") if head else "Die Notiz hat keinen Kopfbereich."
    parts.append(f"## Notiz ({len(lines)} Zeilen)\n\n{info}\n\n{numbered}")
    parts.append(f"## Eintrag\n\n{entry}")
    parts.append("Antworte nur mit dem JSON.")
    return "\n\n".join(parts) + "\n"


# --- Einfügen ------------------------------------------------------------------------------
def apply_inserts(raw: bytes, inserts) -> bytes:
    """Fügt die Texte ein und liefert den neuen Inhalt. Alte Zeilen bleiben Byte für Byte gleich (die letzte
    Zeile bekommt höchstens ein Zeilenende). Ungültiges → EntryError, nichts wird geändert."""
    bom, text = _decode(raw)
    lines = text.splitlines(keepends=True)
    if not isinstance(inserts, list) or not inserts:
        raise EntryError("Die KI hat keine Einfügung vorgeschlagen.")
    if len(inserts) > INSERT_MAX:
        raise EntryError(f"Die KI hat zu viele Einfügungen vorgeschlagen (höchstens {INSERT_MAX}).")
    nl = "\r\n" if lines and lines[0].endswith("\r\n") else "\n"
    head = header_lines(lines)
    groups: dict = {}
    total = 0
    for item in inserts:
        if not isinstance(item, dict):
            raise EntryError("Die Antwort der KI ist ungültig.")
        n, t = item.get("nach_zeile"), item.get("text")
        if isinstance(n, bool) or not isinstance(n, int) or not isinstance(t, str):
            raise EntryError("Die Antwort der KI ist ungültig.")
        if n < 0 or n > len(lines):
            raise EntryError(f"Die KI wollte nach Zeile {n} einfügen, die Notiz hat nur {len(lines)} Zeilen.")
        if 0 < n < head:
            raise EntryError("Die KI wollte in den Kopfbereich der Notiz einfügen. Nichts geändert.")
        if not t.strip() or "\x00" in t or len(t) > INSERT_TEXT_MAX:
            raise EntryError("Die KI hat einen leeren oder zu langen Text vorgeschlagen.")
        total += len(t)
        pos = head if n == 0 else n
        body = t.replace("\r\n", "\n").replace("\r", "\n").strip("\n")
        groups.setdefault(pos, []).append("".join(ln + nl for ln in body.split("\n")))
    if total > ENTRY_MAX * 3:
        raise EntryError("Die KI hat zu viel Text vorgeschlagen.")
    out = list(groups.get(0, []))
    for i, line in enumerate(lines, 1):
        if i in groups and not line.endswith(("\n", "\r")):
            line += nl  # letzte Zeile ohne Zeilenende: nur das Ende ergänzen
        out.append(line)
        out.extend(groups.get(i, []))
    return bom + "".join(out).encode("utf-8")


def append_text(raw: bytes, entry: str) -> bytes:
    """„Unten anhängen“: Eintrag als neuer Absatz ans Ende (mit Leerzeile davor)."""
    bom, text = _decode(raw)
    lines = text.splitlines(keepends=True)
    nl = "\r\n" if lines and lines[0].endswith("\r\n") else "\n"
    body = nl.join(entry.split("\n")) + nl
    if not text:
        return bom + body.encode("utf-8")
    if not text.endswith(("\n", "\r")):
        text += nl
    if text.strip() and not text.endswith(nl + nl) and not text.endswith("\n\n"):
        text += nl
    return bom + (text + body).encode("utf-8")


def diff_lines(old: bytes, new: bytes) -> list:
    """Gegenüberstellung wie bei den Sicherungen: [[op, text]], op ' ', '-', '+' oder '@'; geänderte Zeilenpaare
    bekommen Wortbereiche als drittes Element (K4)."""
    a = old.decode("utf-8", errors="replace").splitlines()
    b = new.decode("utf-8", errors="replace").splitlines()
    out = []
    for ln in difflib.unified_diff(a, b, lineterm="", n=3):
        if ln.startswith(("---", "+++")):
            continue
        out.append(["@", ln] if ln.startswith("@@") else [ln[:1] or " ", ln[1:]])
    return add_word_ranges(out)


# --- Vorschläge im Speicher ------------------------------------------------------------------
_proposals: dict = {}
_lock = threading.Lock()


def _expire(now) -> None:
    for pid in [k for k, p in _proposals.items() if (now - p["created"]).total_seconds() > PROPOSAL_TTL
                or (now - p["created"]).total_seconds() < -60]:
        _proposals.pop(pid, None)
    while len(_proposals) > PROPOSALS_MAX:
        _proposals.pop(min(_proposals, key=lambda k: _proposals[k]["created"]))


def remember(vault_id: str, rel: str, expected: str, new: bytes, now, meta=None) -> str:
    """Legt einen Vorschlag in den Speicher (30 Minuten) und liefert seine Kennung. Auch für Stufe 7 (revise)."""
    pid = secrets.token_hex(12)
    with _lock:
        _expire(now)
        _proposals[pid] = {"vault": vault_id, "rel": rel, "expected": expected, "new": new, "created": now,
                           "meta": meta or {}}
    return pid


def lookup(proposal_id, vault_id: str, expected, now, gone: str) -> dict:
    """Vorschlag zur Kennung, wenn er noch da ist, zum Tresor gehört und der Fingerabdruck passt."""
    with _lock:
        _expire(now)
        p = _proposals.get(proposal_id) if isinstance(proposal_id, str) else None
        if p is None or p["vault"] != vault_id:
            raise ProposalGone(gone)
        if expected != p["expected"]:
            raise vw.WriteConflict("Die Notiz wurde inzwischen geändert. Nichts geschrieben.")
        return dict(p)


def write_proposal(home, vault_id: str, root: Path, p: dict, reason: str, clock) -> dict:
    """Prüft den Fingerabdruck noch einmal, legt die Einzelsicherung an und ersetzt die Datei."""
    rel = p["rel"]
    _, fp_now = _read(root, rel)
    if fp_now != p["expected"]:
        raise vw.WriteConflict("Die Notiz wurde inzwischen geändert. Nichts geschrieben.")
    b = backup.create_single(home, vault_id, root, rel, reason, clock)
    fp = vw.replace_file(root, rel, p["new"], p["expected"])
    return {"fp": fp, "backup": b["id"], "path": rel}


def _read(root: Path, rel: str):
    p = vw.target(root, rel)
    if not p.is_file() or p.is_symlink():
        raise vw.WriteConflict("Die Notiz gibt es nicht mehr.")
    raw = p.read_bytes()
    return raw, vw.fingerprint(p)


def propose(home, vault_id: str, root, rel: str, entry, with_time: bool, ask, clock, intake_heading: str = "") -> dict:
    """ask(prompt, schema, system, cwd) → Antwort der KI als dict. Liefert {id, diff, hinweis, expected}."""
    root = Path(root)
    rel = vw.check_rel(rel)
    entry = check_entry(entry)
    raw, fp = _read(root, rel)
    if len(raw) > NOTE_MAX:
        raise EntryError("Die Notiz ist zu groß für das Einarbeiten (höchstens 100 KB). „Unten anhängen“ geht.")
    _, text = _decode(raw)
    now = clock()
    if with_time:
        entry = with_time_prefix(entry, now)
    rules = rules_for(root, rel)
    intake = intake_section(rules, intake_heading)
    prompt = build_request(text, entry, rules, intake)
    folder = (root / rel).parent
    answer = ask(prompt, SCHEMA, SYSTEM + (INTAKE_SYSTEM if intake else ""), folder)
    if not isinstance(answer, dict):
        raise EntryError("Die Antwort der KI ist ungültig.")
    new = apply_inserts(raw, answer.get("einfuegungen"))
    hint = answer.get("hinweis") if isinstance(answer.get("hinweis"), str) else ""
    pid = remember(vault_id, rel, fp, new, now)
    res = {"id": pid, "diff": diff_lines(raw, new), "hinweis": hint[:2000], "expected": fp, "entry": entry}
    a = answer.get("aufnahme")
    if intake and isinstance(a, dict) and isinstance(a.get("passt"), bool):
        res["aufnahme"] = {"passt": a["passt"], "grund": str(a.get("grund") or "")[:500], "path": intake["path"]}
    return res


def cancel(proposal_id) -> None:
    with _lock:
        _proposals.pop(proposal_id, None)


def accept(home, vault_id: str, root, proposal_id, expected, clock) -> dict:
    """Übernimmt einen Vorschlag: Einzelsicherung, dann Ersetzen mit dem alten Fingerabdruck."""
    root = Path(root)
    p = lookup(proposal_id, vault_id, expected, clock(), "Der Vorschlag ist abgelaufen. Bitte noch einmal einarbeiten lassen.")
    res = write_proposal(home, vault_id, root, p, "vor Eintrag", clock)
    cancel(proposal_id)
    return res


def append(home, vault_id: str, root, rel: str, entry, with_time: bool, expected, clock) -> dict:
    """„Unten anhängen“ ohne KI: schreibt sofort (der Klick ist die Freigabe), vorher Einzelsicherung."""
    root = Path(root)
    rel = vw.check_rel(rel)
    entry = check_entry(entry)
    if not isinstance(expected, str):
        raise EntryError("Ungültige Anfrage.")
    raw, fp_now = _read(root, rel)
    if fp_now != expected:
        raise vw.WriteConflict("Die Notiz wurde inzwischen geändert. Nichts geschrieben.")
    if with_time:
        entry = with_time_prefix(entry, clock())
    new = append_text(raw, entry)
    b = backup.create_single(home, vault_id, root, rel, "vor Eintrag", clock)
    fp = vw.replace_file(root, rel, new, expected)
    return {"fp": fp, "backup": b["id"], "path": rel, "entry": entry}


def parse_json_answer(data: dict) -> dict:
    """Antwort von `claude -p --output-format json`: structured_output, sonst result als JSON."""
    out = data.get("structured_output")
    if isinstance(out, dict):
        return out
    try:
        out = json.loads(data.get("result") or "")
    except (ValueError, TypeError):
        out = None
    if not isinstance(out, dict):
        raise EntryError("Claude Code hat kein gültiges JSON geliefert. Nichts geändert.")
    return out
