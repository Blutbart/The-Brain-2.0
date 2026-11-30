"""Strukturprüfung ohne KI (Stufe 7, V1–V5): rechnet nur aus der Suchdatenbank, liest keine Notiz und ändert nichts.

- doppelte Titel (Groß/Klein egal, NFC)
- fehlende Pflichtfelder im Kopf (Einstellung je Tresor, leer = aus)
- veraltete Seiten: Datumsfeld älter als die Frist („heute“ kommt als Parameter)
- leere Notizen: weniger als EMPTY_CHARS Zeichen Text ohne Kopf
- offene Widersprüche: Abschnitte, deren Überschrift das Suchwort enthält (leer oder „Keine“ zählt nicht)

Alle Listen sind sortiert und auf LIST_MAX begrenzt; die Zahlen zählen alles.
"""
import re
import unicodedata
from datetime import date

from .store import connect

LIST_MAX = 500
EMPTY_CHARS = 20
ITEM_MAX = 200
ITEMS_MAX = 20
_DATE = re.compile(r"^(\d{4})-(\d{2})-(\d{2})")
_LIST_ITEM = re.compile(r"^\s*(?:[-*+]|\d+[.)])\s+(?:\[[ xX]\]\s+)?(.*)$")
NONE_MARKERS = {"", "keine", "keiner", "keines", "–", "-", "—", "nichts", "n/a"}


def _nfc(s: str) -> str:
    return unicodedata.normalize("NFC", s or "")


def _sort_key(s: str) -> tuple:
    base = "".join(ch for ch in unicodedata.normalize("NFD", s) if not unicodedata.combining(ch))
    return (base.casefold(), s)


def _rows(db, sql: str, args=()) -> list:
    con = connect(db)
    if con is None:
        return []
    try:
        return con.execute(sql, args).fetchall()
    finally:
        con.close()


def _limit(items: list) -> dict:
    return {"count": len(items), "items": items[:LIST_MAX]}


def duplicates(db) -> dict:
    """Gleiche Titel in mehreren Notizen: [{title, notes: [{id, title}]}]."""
    groups: dict = {}
    for nid, title in _rows(db, "SELECT id, title FROM notes"):
        groups.setdefault(_nfc(title).casefold().strip(), []).append({"id": nid, "title": title})
    out = []
    for key, notes in groups.items():
        if len(notes) > 1 and key:
            notes.sort(key=lambda n: _sort_key(n["id"]))
            out.append({"title": notes[0]["title"], "notes": notes})
    out.sort(key=lambda g: (_sort_key(g["title"]), g["notes"][0]["id"]))
    return _limit(out)


def missing_fields(db, required) -> dict:
    """Notizen, denen eines der Pflichtfelder fehlt oder bei denen es leer ist. Ohne Pflichtfelder: aus (leer)."""
    req = [r.casefold() for r in (required or []) if isinstance(r, str) and r.strip()]
    if not req:
        return {"count": 0, "items": [], "off": True}
    have: dict = {}
    for nid, key, value in _rows(db, "SELECT note_id, key, value FROM props"):
        if str(value or "").strip():
            have.setdefault(nid, set()).add(key)
    out = []
    for nid, title in _rows(db, "SELECT id, title FROM notes"):
        miss = [r for r in req if r not in have.get(nid, set())]
        if miss:
            out.append({"id": nid, "title": title, "missing": miss})
    out.sort(key=lambda n: (_sort_key(n["title"]), n["id"]))
    res = _limit(out)
    res["off"] = False
    return res


def parse_date(value):
    """JJJJ-MM-TT (auch mit Uhrzeit dahinter) als date, sonst None."""
    m = _DATE.match(str(value or "").strip())
    if not m:
        return None
    try:
        return date(int(m.group(1)), int(m.group(2)), int(m.group(3)))
    except ValueError:
        return None


def months_before(today: date, months: int) -> date:
    """Gleicher Tag `months` Monate früher (am Monatsende auf den letzten Tag gekürzt)."""
    y, m = divmod(today.year * 12 + today.month - 1 - months, 12)
    m += 1
    for day in (today.day, 30, 29, 28):
        try:
            return date(y, m, day)
        except ValueError:
            continue
    return date(y, m, 28)


def months_between(old: date, today: date) -> int:
    """Volle Monate von old bis today (nie negativ)."""
    n = (today.year - old.year) * 12 + today.month - old.month
    if today.day < old.day:
        n -= 1
    return max(0, n)


def stale(db, field: str, months: int, today: date) -> dict:
    """Notizen, deren Datumsfeld älter als die Frist ist. Ohne Feld oder ohne gültiges Datum: nicht veraltet."""
    if not field:
        return {"count": 0, "items": []}
    cutoff = months_before(today, months)
    titles = dict(_rows(db, "SELECT id, title FROM notes"))
    out = []
    for nid, value in _rows(db, "SELECT note_id, value FROM props WHERE key = ?", (field.casefold(),)):
        d = parse_date(value)
        if d is not None and d < cutoff and nid in titles:
            out.append({"id": nid, "title": titles[nid], "date": d.isoformat(), "months": months_between(d, today)})
    out.sort(key=lambda n: (n["date"], _sort_key(n["title"]), n["id"]))
    return _limit(out)


def empty(db) -> dict:
    """Notizen mit weniger als EMPTY_CHARS Zeichen Text (ohne Kopf)."""
    out = [{"id": nid, "title": title, "chars": chars}
           for nid, title, chars in _rows(db, "SELECT id, title, chars FROM notes WHERE chars < ?", (EMPTY_CHARS,))]
    out.sort(key=lambda n: (_sort_key(n["title"]), n["id"]))
    return _limit(out)


def _items(text: str) -> list:
    """Listenpunkte eines Abschnitts (gekürzt); ohne Liste die ersten Zeilen als ein Punkt."""
    lines = [ln for ln in text.splitlines() if ln.strip()]
    items = []
    for ln in lines:
        m = _LIST_ITEM.match(ln)
        if m and m.group(1).strip() and len(ln) - len(ln.lstrip()) < 2:
            items.append(" ".join(m.group(1).split())[:ITEM_MAX])
    if not items and lines:
        items = [" ".join(" ".join(lines[:3]).split())[:ITEM_MAX]]
    return items[:ITEMS_MAX]


def is_none_marker(text: str) -> bool:
    """Leer oder nur „Keine“ / „_Keine._“ / „–“ (auch als Listenpunkt)."""
    lines = [ln for ln in text.splitlines() if ln.strip()]
    if len(lines) > 1:
        return False
    s = lines[0] if lines else ""
    m = _LIST_ITEM.match(s)
    if m:
        s = m.group(1)
    s = re.sub(r"[*_`]", "", s).strip().rstrip(".!").strip().casefold()
    return s in NONE_MARKERS


def conflicts(db, word: str) -> dict:
    """Abschnitte (jede Ebene), deren Überschrift das Suchwort enthält, mit Inhalt. Verschachtelte Treffer im selben
    Abschnitt zählen einmal (der äußere)."""
    w = _nfc(word).casefold().strip()
    if not w:
        return {"count": 0, "items": []}
    rows = _rows(db, "SELECT s.note_id, n.title, s.level, s.heading, s.line, s.end_line, s.text FROM sections s "
                     "JOIN notes n ON n.id = s.note_id ORDER BY s.note_id, s.line")
    out, open_until = [], {}
    for nid, title, level, heading, line, end, text in rows:
        if w not in _nfc(heading).casefold():
            continue
        if open_until.get(nid, 0) >= line:
            continue  # liegt in einem schon gefundenen Abschnitt
        if is_none_marker(text):
            continue
        open_until[nid] = end
        out.append({"id": nid, "title": title, "heading": heading, "level": level, "line": line,
                    "items": _items(text)})
    out.sort(key=lambda n: (_sort_key(n["title"]), n["id"], n["line"]))
    return _limit(out)


def all_lists(db, v, today: date) -> dict:
    """Alle Prüfungen für die Seite Pflege und die Kacheln. v: VaultConfig."""
    return {
        "duplicates": duplicates(db),
        "missing": missing_fields(db, v.care_required),
        "stale": stale(db, v.care_updated_field, v.care_stale_months, today),
        "empty": empty(db),
        "conflicts": conflicts(db, v.care_conflict_word),
    }
