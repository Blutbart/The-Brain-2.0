"""KI-Prüfung auf Widersprüche (Stufe 7, V18–V25): nur per Knopf, nur Geändertes, schreibt nie in den Tresor.

- Geändert heißt: Inhalt ohne Kopf (sha256) anders als bei der letzten Prüfung dieser Notiz oder noch nie geprüft.
  Der Prüfstand liegt in den App-Daten (vaults/<Tresor>/check-state.json).
- Je Notiz bis zu 5 Partner: erst Verweise in beide Richtungen, dann Notizen im selben Cluster mit gemeinsamen
  seltenen Wörtern (FTS mit den 8 seltensten Wörtern aus Titel und Überschriften).
- Die KI antwortet nur mit JSON. Der Kern behält nur Funde, deren beide Zitate wirklich in den Notizen stehen und
  deren Partner mitgeschickt wurde. Der Rest wird nur gezählt.
- Eine Prüfung zur Zeit, im Hintergrund, abbrechbar (nach der laufenden Notiz). Bericht in den App-Daten
  pruefungen/<Tresor>/<id>.json (Ordner 0700, Dateien 0600), die letzten KEEP bleiben.
- „Kein Widerspruch“ merkt sich den Fund (beide Pfade, beide normalisierten Zitate) und lässt ihn künftig weg.
- „Als Kommentar übernehmen“ legt über comments.add einen Kommentar in Notiz A an.
"""
import hashlib
import json
import os
import re
import secrets
import sqlite3
import threading
import unicodedata
from pathlib import Path

from . import comments, entry
from . import vaultwrite as vw
from .store import connect

KEEP = 20
PARTNERS = 5
RARE_WORDS = 8
NOTE_MAX = 100 * 1024          # größere Notizen werden weder geprüft noch als Partner genommen
REQUEST_MAX = 80_000           # Zeichen Notiztext je Anfrage (A plus Partner)
OWN_MAX = 60_000               # so viel von A selbst, der Rest bleibt für die Partner
PARTNER_MIN = 500              # kürzere Reste lohnen nicht
FINDINGS_MAX = 5
TEXT_MAX = 1000
QUOTE_MIN = 3                  # normalisierte Zeichen
OUT_TOKENS = 800               # angenommene Antwortlänge je Anfrage für die Kostenschätzung
SKIP_TYPES = {"vorplanung"}
_ID = re.compile(r"^\d{8}-\d{6}-[0-9a-f]{6}$")
_WORD = re.compile(r"\w+")

# Preise in US-Dollar je 1 Mio. Token (Eingabe, Ausgabe), Stand November 2026
PRICES = {
    "claude-opus-5-5": (4.0, 20.0), "claude-opus-5": (5.0, 25.0), "claude-opus-4-8": (5.0, 25.0),
    "claude-opus-4-7": (5.0, 25.0), "claude-opus-4-6": (5.0, 25.0), "claude-sonnet-5-5": (2.0, 10.0),
    "claude-sonnet-5": (2.0, 10.0), "claude-sonnet-4-6": (3.0, 15.0), "claude-haiku-5-5": (0.10, 0.50),
    "claude-haiku-4-5": (1.0, 5.0), "claude-fable-5-2": (8.0, 40.0), "claude-fable-5-1": (10.0, 50.0),
    "claude-fable-5": (10.0, 50.0),
}

SCHEMA = {
    "type": "object",
    "properties": {
        "funde": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "a": {"type": "object",
                          "properties": {"zeile": {"type": "integer"}, "zitat": {"type": "string"}},
                          "required": ["zeile", "zitat"], "additionalProperties": False},
                    "b": {"type": "object",
                          "properties": {"notiz": {"type": "string"}, "zeile": {"type": "integer"},
                                         "zitat": {"type": "string"}},
                          "required": ["notiz", "zeile", "zitat"], "additionalProperties": False},
                    "erklaerung": {"type": "string"},
                    "sicherheit": {"type": "string", "enum": ["hoch", "mittel"]},
                },
                "required": ["a", "b", "erklaerung", "sicherheit"],
                "additionalProperties": False,
            },
        },
    },
    "required": ["funde"],
    "additionalProperties": False,
}

SYSTEM = (
    "Du prüfst eine Markdown-Notiz (A) auf inhaltliche Widersprüche zu anderen Notizen (Partner). Melde nur echte "
    "Widersprüche in Zahlen, Daten, Aussagen oder Zuständen, keine Stilfragen, keine Lücken und keine bloßen "
    "Unterschiede im Detailgrad. Stellen, die schon in einem Abschnitt über Widersprüche stehen, meldest du nicht "
    "noch einmal. Zitiere wörtlich und kurz (ein Satz oder Satzteil) aus A und aus dem Partner, mit der Zeilennummer "
    "aus der Vorlage. notiz ist der Pfad des Partners genau wie angegeben. Höchstens 5 Funde. Wenn es keinen echten "
    "Widerspruch gibt, antworte mit leerer Liste. Antworte nur mit JSON nach dem Schema: "
    "{\"funde\": [{\"a\": {\"zeile\": N, \"zitat\": \"…\"}, \"b\": {\"notiz\": \"<Pfad>\", \"zeile\": N, "
    "\"zitat\": \"…\"}, \"erklaerung\": \"kurz auf Deutsch\", \"sicherheit\": \"hoch|mittel\"}]}."
)


class CheckError(Exception):
    """Prüfung kann nicht starten oder der Fund gibt es nicht. Es wurde nichts geändert."""


# --- Hilfen ----------------------------------------------------------------------------------
def _nfc(s: str) -> str:
    return unicodedata.normalize("NFC", s or "")


def _rows(db, sql: str, args=()) -> list:
    con = connect(db)
    if con is None:
        return []
    try:
        return con.execute(sql, args).fetchall()
    except sqlite3.Error:
        return []
    finally:
        con.close()


def _write_private(p: Path, text: str) -> None:
    tmp = p.with_name(p.name + ".tmp")
    fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w", encoding="utf-8") as f:
        f.write(text)
    os.chmod(tmp, 0o600)
    os.replace(tmp, p)


def _load(p: Path, default):
    try:
        data = json.loads(p.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return default
    return data if isinstance(data, type(default)) else default


def _vault_dir(home, vault_id: str) -> Path:
    d = Path(home) / "vaults" / vault_id
    d.mkdir(parents=True, exist_ok=True)
    return d


def report_dir(home, vault_id: str) -> Path:
    base = Path(home) / "pruefungen"
    base.mkdir(parents=True, exist_ok=True)
    os.chmod(base, 0o700)
    d = base / vault_id
    d.mkdir(parents=True, exist_ok=True)
    os.chmod(d, 0o700)
    return d


def read_note(root, rel: str):
    """Text einer Notiz (ohne BOM) oder None, wenn sie fehlt oder zu groß ist."""
    try:
        p = vw.target(Path(root), vw.check_rel(rel))
    except (ValueError, OSError):
        return None
    try:
        if not p.is_file() or p.is_symlink() or p.stat().st_size > NOTE_MAX:
            return None
        raw = p.read_bytes()
    except OSError:
        return None
    return entry._decode(raw)[1]


def body_hash(text: str) -> str:
    """sha256 des Inhalts ohne Kopfbereich (Zeilenenden vereinheitlicht)."""
    lines = text.replace("\r\n", "\n").split("\n")
    head = entry.header_lines([ln + "\n" for ln in lines])
    return hashlib.sha256("\n".join(lines[head:]).encode("utf-8")).hexdigest()


def _skipped_ids(db) -> set:
    """Notizen mit typ: vorplanung."""
    return {nid for nid, val in _rows(db, "SELECT note_id, value FROM props WHERE key = 'typ'")
            if _nfc(val).casefold().strip() in SKIP_TYPES}


# --- Was wird geprüft? (V18) -----------------------------------------------------------------
def _state_file(home, vault_id: str) -> Path:
    return _vault_dir(home, vault_id) / "check-state.json"


def load_state(home, vault_id: str) -> dict:
    return _load(_state_file(home, vault_id), {})


def mark_checked(home, vault_id: str, rel: str, digest: str) -> None:
    st = load_state(home, vault_id)
    st[rel] = digest
    _write_private(_state_file(home, vault_id), json.dumps(st, ensure_ascii=False, sort_keys=True))


def changed_notes(home, vault_id: str, root, db, limit: int) -> dict:
    """Geänderte oder nie geprüfte Notizen, zuletzt geänderte zuerst: {"notes": [Pfad, …], "total": N}."""
    st = load_state(home, vault_id)
    skip = _skipped_ids(db)
    out = []
    for nid, path, size in _rows(db, "SELECT id, path, size FROM notes ORDER BY mtime DESC, id"):
        if nid in skip or (size or 0) > NOTE_MAX:
            continue
        text = read_note(root, path)
        if text is None:
            continue
        if st.get(path) != body_hash(text):
            out.append(path)
    return {"notes": out[:max(1, int(limit))], "total": len(out)}


# --- Partner (V19) ---------------------------------------------------------------------------
def _fts_count(con, word: str) -> int:
    try:
        return con.execute("SELECT COUNT(*) FROM notes_fts WHERE notes_fts MATCH ?", (f'"{word}"',)).fetchone()[0]
    except sqlite3.Error:
        return 0


def rare_words(db, note_id: str, k: int = RARE_WORDS) -> list:
    """Die k seltensten Wörter aus Titel und Überschriften (die mindestens eine andere Notiz auch hat)."""
    con = connect(db)
    if con is None:
        return []
    try:
        row = con.execute("SELECT title FROM notes WHERE id = ?", (note_id,)).fetchone()
        if row is None:
            return []
        texts = [row[0] or ""] + [h for (h,) in con.execute("SELECT heading FROM sections WHERE note_id = ?",
                                                             (note_id,))]
        words = []
        for t in texts:
            for w in _WORD.findall(_nfc(t).casefold()):
                if len(w) >= 4 and not w.isdigit() and "_" not in w and w not in words:
                    words.append(w)
        scored = [(n, w) for w in words if (n := _fts_count(con, w)) >= 2]
    finally:
        con.close()
    scored.sort()
    return [w for _, w in scored[:k]]


def rarest_words(db, text: str, k: int = RARE_WORDS, scan: int = 300) -> list:
    """Die k seltensten Wörter eines Textes (mindestens 2 Notizen haben sie; die ersten `scan` verschiedenen Wörter)."""
    words = []
    for w in _WORD.findall(_nfc(text).casefold()):
        if len(w) >= 4 and not w.isdigit() and "_" not in w and w not in words:
            words.append(w)
            if len(words) >= scan:
                break
    con = connect(db)
    if con is None or not words:
        return []
    try:
        scored = [(n, w) for w in words if (n := _fts_count(con, w)) >= 2]
    finally:
        con.close()
    scored.sort()
    return [w for _, w in scored[:k]]


def similar_notes(db, words: list, limit: int = 20, cluster: str = None) -> list:
    """Notizen mit diesen Wörtern, beste zuerst (bm25): [(id, title)]."""
    if not words:
        return []
    q = " OR ".join(f'"{w}"' for w in words)
    sql = "SELECT f.id, n.title FROM notes_fts f JOIN notes n ON n.id = f.id WHERE notes_fts MATCH ?"
    args = [q]
    if cluster is not None:
        sql += " AND n.cluster = ?"
        args.append(cluster)
    return _rows(db, sql + " ORDER BY bm25(notes_fts), f.id LIMIT ?", (*args, limit))


def partners(db, note_id: str, k: int = PARTNERS) -> list:
    """Bis zu k Partner [{id, path, title, why: link|cluster}]. Ohne Notizen über 100 KB und typ: vorplanung.
    (Der Kommentar-Ordner ist schon nicht im Index.)"""
    con = connect(db)
    if con is None:
        return []
    skip = _skipped_ids(db) | {note_id}
    try:
        info = {nid: (path, title, cluster, size or 0)
                for nid, path, title, cluster, size in con.execute("SELECT id, path, title, cluster, size FROM notes")}
        if note_id not in info:
            return []
        linked = sorted({t for (t,) in con.execute("SELECT target FROM edges WHERE source = ?", (note_id,))} |
                        {s for (s,) in con.execute("SELECT source FROM edges WHERE target = ?", (note_id,))},
                        key=lambda n: (info.get(n, ("", ""))[1].casefold(), n))
        out = []

        def take(nid, why):
            if nid in skip or nid not in info or info[nid][3] > NOTE_MAX or any(p["id"] == nid for p in out):
                return
            out.append({"id": nid, "path": info[nid][0], "title": info[nid][1], "why": why})

        for nid in linked:
            if len(out) >= k:
                break
            take(nid, "link")
        words = rare_words(db, note_id) if len(out) < k else []
        for nid, _ in similar_notes(db, words, 50, info[note_id][2]):
            if len(out) >= k:
                break
            take(nid, "cluster")
    finally:
        con.close()
    return out


# --- Auftrag und Antwort (V20, V21) ----------------------------------------------------------
def _numbered(text: str, limit: int):
    """Zeilen mit Nummern, höchstens limit Zeichen; (Text, gekürzt?)."""
    out, size = [], 0
    for i, ln in enumerate(text.splitlines(), 1):
        row = f"{i:>4}| {ln}"
        if size + len(row) + 1 > limit:
            return "\n".join(out) + "\n…(gekürzt)", True
        out.append(row)
        size += len(row) + 1
    return "\n".join(out), False


def prepare(root, db, rel: str, note_id: str = None) -> dict:
    """Auftrag für eine Notiz: {rel, title, text, partners: [{path, title, text}], prompt}. None, wenn sie fehlt."""
    text = read_note(root, rel)
    if text is None:
        return None
    nid = note_id or re.sub(r"\.md$", "", rel, flags=re.IGNORECASE)
    rows = _rows(db, "SELECT title FROM notes WHERE id = ?", (nid,))
    title = rows[0][0] if rows else rel
    own, _ = _numbered(text, OWN_MAX)
    budget = REQUEST_MAX - len(own)
    parts = [f"## Notiz A: {rel} („{title}“)\n\n{own}"]
    sent = []
    for p in partners(db, nid):
        if budget < PARTNER_MIN:
            break
        ptext = read_note(root, p["path"])
        if ptext is None:
            continue
        body, _ = _numbered(ptext, budget)
        budget -= len(body)
        sent.append({"path": p["path"], "title": p["title"], "text": ptext, "why": p["why"]})
        parts.append(f"## Partner: {p['path']} („{p['title']}“)\n\n{body}")
    if not sent:
        return {"rel": rel, "title": title, "text": text, "partners": [], "prompt": ""}
    parts.append("Prüfe A gegen die Partner. Antworte nur mit dem JSON.")
    return {"rel": rel, "title": title, "text": text, "partners": sent, "prompt": "\n\n".join(parts) + "\n"}


def finding_key(a_path: str, a_quote: str, b_path: str, b_quote: str) -> str:
    """Schlüssel für „Kein Widerspruch“ (V25): beide Pfade, beide normalisierten Zitate, Reihenfolge egal."""
    pair = sorted([[a_path, comments.normalize(a_quote).casefold()], [b_path, comments.normalize(b_quote).casefold()]])
    return hashlib.sha256(json.dumps(pair, ensure_ascii=False).encode("utf-8")).hexdigest()[:32]


def _clean(s, n=TEXT_MAX) -> str:
    return " ".join(str(s or "").split())[:n]


def parse_answer(answer, req: dict, ignored=()) -> tuple:
    """(Funde, verworfen, ausgeblendet). Nur Funde mit beiden Zitaten im Text und mitgeschicktem Partner."""
    items = answer.get("funde") if isinstance(answer, dict) else None
    if not isinstance(items, list):
        raise CheckError("Die Antwort von Claude ist ungültig.")
    by_path = {p["path"]: p for p in req["partners"]}
    by_stem = {re.sub(r"\.md$", "", p["path"], flags=re.IGNORECASE): p for p in req["partners"]}
    ignored = set(ignored or ())
    out, dropped, hidden, seen = [], 0, 0, set()
    for it in items:
        if len(out) >= FINDINGS_MAX:
            break
        try:
            a, b = it["a"], it["b"]
            qa, qb = _clean(a["zitat"], 2000), _clean(b["zitat"], 2000)
            partner = by_path.get(str(b["notiz"]).strip()) or by_stem.get(str(b["notiz"]).strip())
        except (KeyError, TypeError, AttributeError):
            dropped += 1
            continue
        if partner is None or len(comments.normalize(qa)) < QUOTE_MIN or len(comments.normalize(qb)) < QUOTE_MIN:
            dropped += 1
            continue
        la = a.get("zeile") if isinstance(a.get("zeile"), int) else 0
        lb = b.get("zeile") if isinstance(b.get("zeile"), int) else 0
        hit_a = comments.find_quote(req["text"], qa, la)
        hit_b = comments.find_quote(partner["text"], qb, lb)
        if hit_a is None or hit_b is None:
            dropped += 1
            continue
        key = finding_key(req["rel"], qa, partner["path"], qb)
        if key in seen:
            continue
        seen.add(key)
        if key in ignored:
            hidden += 1
            continue
        sure = it.get("sicherheit") if it.get("sicherheit") in ("hoch", "mittel") else "mittel"
        out.append({"key": key, "a": {"path": req["rel"], "title": req["title"], "line": hit_a[0], "quote": qa},
                    "b": {"path": partner["path"], "title": partner["title"], "line": hit_b[0], "quote": qb},
                    "explanation": _clean(it.get("erklaerung")), "certainty": sure, "state": "neu"})
    return out, dropped, hidden


# --- Schätzung (V18) -------------------------------------------------------------------------
def estimate(root, db, rels: list, engine: str, model: str) -> dict:
    reqs = [r for r in (prepare(root, db, rel) for rel in rels) if r and r["prompt"]]
    chars = sum(len(SYSTEM) + len(r["prompt"]) for r in reqs)
    out = {"notes": len(rels), "requests": len(reqs), "chars": chars, "engine": engine, "model": model,
           "cost_usd": None, "without_partner": len(rels) - len(reqs)}
    if engine == "api":
        price = PRICES.get(model)
        if price:
            tokens_in, tokens_out = chars / 4, OUT_TOKENS * len(reqs)
            out["cost_usd"] = round((tokens_in * price[0] + tokens_out * price[1]) / 1_000_000, 4)
            out["hint"] = "Ungefähr, Zeichen geteilt durch 4 als Token."
        else:
            out["hint"] = "Für dieses Modell ist kein Preis hinterlegt."
    else:
        out["hint"] = "Läuft über dein Abo."
    return out


# --- Ablauf (V22) ----------------------------------------------------------------------------
_lock = threading.Lock()
_active = None  # laufende Prüfung (Check)


class Check:
    def __init__(self, home, vault_id, root, db, rels, ask, clock, engine, model, keep):
        now = clock()
        self.id = f"{now:%Y%m%d-%H%M%S}-{secrets.token_hex(3)}"
        self.home, self.vault, self.root, self.db = home, vault_id, Path(root), db
        self.rels, self.ask, self.clock, self.keep = list(rels), ask, clock, keep
        self.engine, self.model = engine, model
        self.started, self.ended = now, None
        self.status, self.current, self.done = "running", "", 0
        self.findings, self.failed, self.dropped, self.hidden, self.no_partner = [], [], 0, 0, []
        self.cancel_requested = False
        self.thread = None
        self.guard = threading.Lock()

    def summary(self) -> dict:
        with self.guard:
            return {"id": self.id, "vault": self.vault, "status": self.status, "engine": self.engine,
                    "model": self.model, "started": self.started.isoformat(timespec="seconds"),
                    "ended": self.ended.isoformat(timespec="seconds") if self.ended else None,
                    "total": len(self.rels), "done": self.done, "current": self.current, "notes": list(self.rels),
                    "findings": [dict(f, n=i) for i, f in enumerate(self.findings)], "dropped": self.dropped,
                    "hidden": self.hidden, "failed": list(self.failed), "no_partner": list(self.no_partner)}

    def save(self) -> None:
        try:
            save_report(self.home, self.summary(), self.keep)
        except OSError:
            pass

    def run(self) -> None:
        global _active
        try:
            ignored = set(load_ignored(self.home, self.vault))
            for rel in self.rels:
                if self.cancel_requested:
                    break
                with self.guard:
                    self.current = rel
                try:
                    req = prepare(self.root, self.db, rel)
                    if req is None:
                        raise CheckError("Notiz nicht gefunden oder größer als 100 KB.")
                    if not req["partners"]:
                        with self.guard:
                            self.no_partner.append(rel)
                    else:
                        answer = self.ask(req["prompt"], SCHEMA, SYSTEM, self.root)
                        found, dropped, hidden = parse_answer(answer, req, ignored)
                        with self.guard:
                            have = {f["key"] for f in self.findings}
                            self.findings.extend(f for f in found if f["key"] not in have)
                            self.dropped += dropped
                            self.hidden += hidden
                    mark_checked(self.home, self.vault, rel, body_hash(req["text"]))
                except Exception as e:  # eine Notiz scheitert, die Prüfung läuft weiter
                    with self.guard:
                        self.failed.append({"note": rel, "error": _clean(e, 300) or type(e).__name__})
                with self.guard:
                    self.done += 1
                self.save()
            with self.guard:
                self.status = "cancelled" if self.cancel_requested and self.done < len(self.rels) else "done"
        except Exception as e:
            with self.guard:
                self.status = "failed"
                self.failed.append({"note": "", "error": _clean(e, 300)})
        finally:
            with self.guard:
                self.ended = self.clock()
                self.current = ""
            self.save()
            with _lock:
                if _active is self:
                    _active = None


def start(home, vault_id: str, root, db, rels, ask, clock, engine="claude_code", model="", keep=KEEP) -> dict:
    """Startet die Prüfung im Faden. Läuft schon eine → CheckError."""
    global _active
    rels = [r for r in dict.fromkeys(rels or []) if isinstance(r, str)]
    if not rels:
        raise CheckError("Es gibt nichts zu prüfen.")
    with _lock:
        if _active is not None:
            raise CheckError("Es läuft schon eine Prüfung. Bitte warten oder abbrechen.")
        c = Check(home, vault_id, root, db, rels, ask, clock, engine, model, keep)
        _active = c
    c.save()
    c.thread = threading.Thread(target=c.run, daemon=True)
    c.thread.start()
    return c.summary()


def active():
    with _lock:
        return _active


def status(home, check_id: str):
    c = active()
    if c is not None and c.id == check_id:
        return c.summary()
    return load_report(home, check_id)


def cancel(check_id: str) -> bool:
    c = active()
    if c is None or c.id != check_id:
        return False
    c.cancel_requested = True
    return True


def wait(timeout=None) -> None:
    c = active()
    if c is not None and c.thread is not None:
        c.thread.join(timeout)


# --- Berichte (V23) --------------------------------------------------------------------------
def _report_path(home, check_id: str):
    if not isinstance(check_id, str) or not _ID.match(check_id):
        return None
    base = Path(home) / "pruefungen"
    if not base.is_dir():
        return None
    for d in sorted(base.iterdir()):
        p = d / f"{check_id}.json"
        if d.is_dir() and p.is_file():
            return p
    return None


def save_report(home, data: dict, keep: int = KEEP) -> None:
    d = report_dir(home, data["vault"])
    _write_private(d / f"{data['id']}.json", json.dumps(data, ensure_ascii=False, indent=1))
    c = active()
    running = c.id if c is not None else None
    ids = sorted((p.stem for p in d.glob("*.json") if _ID.match(p.stem) and p.stem != running), reverse=True)
    for rid in ids[max(0, keep - (1 if running and (d / f"{running}.json").exists() else 0)):]:
        try:
            (d / f"{rid}.json").unlink()
        except OSError:
            pass


def load_report(home, check_id: str):
    p = _report_path(home, check_id)
    if p is None:
        return None
    data = _load(p, {})
    return data or None


def list_reports(home, vault_id: str) -> list:
    """Die letzten Berichte eines Tresors, neueste zuerst (ohne Funde)."""
    d = Path(home) / "pruefungen" / vault_id
    out = []
    if not d.is_dir():
        return out
    for p in sorted(d.glob("*.json"), reverse=True):
        if not _ID.match(p.stem):
            continue
        data = _load(p, {})
        if not data:
            continue
        fs = data.get("findings") or []
        out.append({"id": data.get("id"), "status": data.get("status"), "started": data.get("started"),
                    "total": data.get("total"), "done": data.get("done"), "findings": len(fs),
                    "open": sum(1 for f in fs if f.get("state") == "neu")})
    return out


def _update_finding(home, check_id: str, n, state: str, extra=None) -> dict:
    c = active()
    if c is not None and c.id == check_id:
        raise CheckError("Die Prüfung läuft noch. Bitte bis zum Ende warten.")
    p = _report_path(home, check_id)
    data = _load(p, {}) if p else {}
    fs = data.get("findings") or []
    if not isinstance(n, int) or isinstance(n, bool) or not 0 <= n < len(fs):
        raise CheckError("Diesen Fund gibt es nicht.")
    fs[n]["state"] = state
    if extra:
        fs[n].update(extra)
    _write_private(p, json.dumps(data, ensure_ascii=False, indent=1))
    return data


def finding(home, check_id: str, n) -> dict:
    data = load_report(home, check_id) or {}
    fs = data.get("findings") or []
    if not isinstance(n, int) or isinstance(n, bool) or not 0 <= n < len(fs):
        raise CheckError("Diesen Fund gibt es nicht.")
    return dict(fs[n], vault=data.get("vault"))


# --- Kein Widerspruch (V25) ------------------------------------------------------------------
def _ignored_file(home, vault_id: str) -> Path:
    return _vault_dir(home, vault_id) / "check-ignored.json"


def load_ignored(home, vault_id: str) -> dict:
    return _load(_ignored_file(home, vault_id), {})


def ignore(home, vault_id: str, check_id: str, n, now) -> dict:
    f = finding(home, check_id, n)
    data = load_ignored(home, vault_id)
    data[f["key"]] = {"a": f["a"]["path"], "a_quote": f["a"]["quote"], "b": f["b"]["path"],
                      "b_quote": f["b"]["quote"], "date": now.strftime("%Y-%m-%d")}
    _write_private(_ignored_file(home, vault_id), json.dumps(data, ensure_ascii=False, indent=1, sort_keys=True))
    _update_finding(home, check_id, n, "ausgeblendet")
    return {"key": f["key"], "count": len(data)}


def unignore(home, vault_id: str, key: str) -> dict:
    data = load_ignored(home, vault_id)
    if key not in data:
        raise CheckError("Diesen ausgeblendeten Fund gibt es nicht.")
    del data[key]
    _write_private(_ignored_file(home, vault_id), json.dumps(data, ensure_ascii=False, indent=1, sort_keys=True))
    return {"count": len(data)}


def ignored_list(home, vault_id: str) -> list:
    data = load_ignored(home, vault_id)
    return sorted(({"key": k, **v} for k, v in data.items() if isinstance(v, dict)),
                  key=lambda x: (x.get("date", ""), x["key"]), reverse=True)


# --- Als Kommentar übernehmen (V24) ----------------------------------------------------------
def comment_text(f: dict) -> str:
    link = re.sub(r"\.md$", "", f["b"]["path"], flags=re.IGNORECASE)
    expl = f.get("explanation", "").strip().rstrip(".!?;: ")
    expl = f" {expl}." if expl else ""
    return (f"Möglicher Widerspruch zu [[{link}]] (Zeile {f['b']['line']}): ‚{f['b']['quote']}‘.{expl} "
            "Bitte prüfen und nach den Regeln des Tresors behandeln.")


def to_comment(home, vault_id: str, root, comment_dir: str, check_id: str, n, now) -> dict:
    f = finding(home, check_id, n)
    if f.get("vault") != vault_id:
        raise CheckError("Der Fund gehört zu einem anderen Tresor.")
    if f.get("state") == "uebernommen":
        raise CheckError("Dieser Fund ist schon als Kommentar übernommen.")
    rel = f["a"]["path"]
    text = read_note(root, rel)
    if text is None:
        raise CheckError("Die Notiz gibt es nicht mehr.")
    expected = comments.load(Path(root), comment_dir, rel)[1]
    res = comments.add(Path(root), comment_dir, rel, text, f["a"]["quote"], f["a"]["line"], None, comment_text(f),
                       now, expected)
    _update_finding(home, check_id, n, "uebernommen", {"comment": res["comment"]["id"]})
    return {"comment": res["comment"], "note": rel}
