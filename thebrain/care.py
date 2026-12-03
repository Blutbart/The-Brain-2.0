"""Strukturprüfung ohne KI (Stufe 7, V1–V5): rechnet nur aus der Suchdatenbank, liest keine Notiz und ändert nichts.

- doppelte Titel (Groß/Klein egal, NFC)
- fehlende Pflichtfelder im Kopf (Einstellung je Tresor, leer = aus)
- veraltete Seiten: Datumsfeld älter als die Frist („heute“ kommt als Parameter)
- leere Notizen: weniger als EMPTY_CHARS Zeichen Text ohne Kopf
- offene Widersprüche: Abschnitte, deren Überschrift das Suchwort enthält (leer oder „Keine“ zählt nicht)
Stufe 8b:
- Gebrauchsdateien (CLAUDE.md, AGENTS.md, STATUS.md …) und Pflege-Ausschlüsse fehlen in allen Listen
- dünne Hauptseiten: wenig Text, viele Rückverweise
- fehlende Seiten: Verweisziele ohne Notiz, auf die mehrere Notizen zeigen
- tote Quellenangaben: Pfade im Quellen-Feld, die es im Tresor nicht gibt (liest dafür nur den Kopf von der Platte)
- Projektwissen nicht nachgeführt: Statusdatei im Projektordner neuer als die Brain-Seiten dazu

Alle Listen sind sortiert und auf LIST_MAX begrenzt; die Zahlen zählen alles.
"""
import re
import unicodedata
from datetime import date

from .note import parse_frontmatter
from .scan import rule_matcher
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


def skip_filter(v):
    """Prüffunktion (Pfad → True = nicht in der Pflege): Gebrauchsdateien und Pflege-Ausschlüsse des Tresors."""
    usage = {_nfc(u).casefold() for u in (getattr(v, "usage_files", None) or []) if isinstance(u, str)}
    match = rule_matcher(getattr(v, "care_exclude", None) or [])

    def skip(path: str) -> bool:
        p = _nfc(path)
        return p.rsplit("/", 1)[-1].casefold() in usage or match(p)
    return skip


def skipped_ids(db, v) -> frozenset:
    """Kennungen der Notizen, die die Pflege übergeht."""
    skip = skip_filter(v)
    return frozenset(nid for nid, path in _rows(db, "SELECT id, path FROM notes") if skip(path))


def duplicates(db, skip=frozenset()) -> dict:
    """Gleiche Titel in mehreren Notizen: [{title, notes: [{id, title}]}]."""
    groups: dict = {}
    for nid, title in _rows(db, "SELECT id, title FROM notes"):
        if nid in skip:
            continue
        groups.setdefault(_nfc(title).casefold().strip(), []).append({"id": nid, "title": title})
    out = []
    for key, notes in groups.items():
        if len(notes) > 1 and key:
            notes.sort(key=lambda n: _sort_key(n["id"]))
            out.append({"title": notes[0]["title"], "notes": notes})
    out.sort(key=lambda g: (_sort_key(g["title"]), g["notes"][0]["id"]))
    return _limit(out)


def missing_fields(db, required, skip=frozenset()) -> dict:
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
        if nid in skip:
            continue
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


def stale(db, field: str, months: int, today: date, skip=frozenset()) -> dict:
    """Notizen, deren Datumsfeld älter als die Frist ist. Ohne Feld oder ohne gültiges Datum: nicht veraltet."""
    if not field:
        return {"count": 0, "items": []}
    cutoff = months_before(today, months)
    titles = dict(_rows(db, "SELECT id, title FROM notes"))
    out = []
    for nid, value in _rows(db, "SELECT note_id, value FROM props WHERE key = ?", (field.casefold(),)):
        d = parse_date(value)
        if d is not None and d < cutoff and nid in titles and nid not in skip:
            out.append({"id": nid, "title": titles[nid], "date": d.isoformat(), "months": months_between(d, today)})
    out.sort(key=lambda n: (n["date"], _sort_key(n["title"]), n["id"]))
    return _limit(out)


def empty(db, skip=frozenset()) -> dict:
    """Notizen mit weniger als EMPTY_CHARS Zeichen Text (ohne Kopf)."""
    out = [{"id": nid, "title": title, "chars": chars}
           for nid, title, chars in _rows(db, "SELECT id, title, chars FROM notes WHERE chars < ?", (EMPTY_CHARS,))
           if nid not in skip]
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


def conflicts(db, word: str, skip=frozenset()) -> dict:
    """Abschnitte (jede Ebene), deren Überschrift das Suchwort enthält, mit Inhalt. Verschachtelte Treffer im selben
    Abschnitt zählen einmal (der äußere)."""
    w = _nfc(word).casefold().strip()
    if not w:
        return {"count": 0, "items": []}
    rows = _rows(db, "SELECT s.note_id, n.title, s.level, s.heading, s.line, s.end_line, s.text FROM sections s "
                     "JOIN notes n ON n.id = s.note_id ORDER BY s.note_id, s.line")
    out, open_until = [], {}
    for nid, title, level, heading, line, end, text in rows:
        if nid in skip or w not in _nfc(heading).casefold():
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


# --- Stufe 8b ------------------------------------------------------------------------------
def _in_degree(db) -> dict:
    """Zahl der verschiedenen Notizen, die auf eine Notiz verweisen (ohne Verweise auf sich selbst)."""
    out: dict = {}
    for target, n in _rows(db, "SELECT target, COUNT(DISTINCT source) FROM edges WHERE source != target "
                               "GROUP BY target"):
        out[target] = n
    return out


def thin(db, max_chars: int, min_mentions: int, skip=frozenset()) -> dict:
    """Dünne Hauptseiten: mindestens EMPTY_CHARS, aber weniger als max_chars Zeichen Text und mindestens
    min_mentions Rückverweise (leere Notizen stehen schon unter „leer“)."""
    ins = _in_degree(db)
    out = []
    for nid, title, chars in _rows(db, "SELECT id, title, chars FROM notes WHERE chars >= ? AND chars < ?",
                                   (EMPTY_CHARS, max_chars)):
        k = ins.get(nid, 0)
        if k >= min_mentions and nid not in skip:
            out.append({"id": nid, "title": title, "chars": chars, "mentions": k})
    out.sort(key=lambda n: (-n["mentions"], _sort_key(n["title"]), n["id"]))
    return _limit(out)


def _target_key(target: str) -> str:
    t = _nfc(target).strip().split("#", 1)[0].split("|", 1)[0].strip()
    if t.lower().endswith(".md"):
        t = t[:-3]
    return t.casefold()


def missing_pages(broken, titles: dict, min_notes: int, skip=frozenset()) -> dict:
    """Verweisziele ohne Notiz, auf die mindestens min_notes verschiedene Notizen zeigen.
    broken: [(Quelle, Ziel)] aus dem Einlesen. Ergebnis: [{target, count, notes: [{id, title}]}]."""
    groups: dict = {}
    names: dict = {}
    for src, target in broken:
        if not isinstance(src, str) or not isinstance(target, str) or src in skip:
            continue
        key = _target_key(target)
        if not key:
            continue
        groups.setdefault(key, set()).add(src)
        names.setdefault(key, target.split("#", 1)[0].split("|", 1)[0].strip())
    out = []
    for key, srcs in groups.items():
        if len(srcs) >= min_notes:
            notes = sorted(({"id": s, "title": titles.get(s, s)} for s in srcs), key=lambda n: (_sort_key(n["title"]), n["id"]))
            out.append({"target": names[key], "count": len(srcs), "notes": notes[:ITEMS_MAX]})
    out.sort(key=lambda g: (-g["count"], _sort_key(g["target"])))
    return _limit(out)


_EXT = re.compile(r"\.[A-Za-z0-9]{1,6}$")
_REF_ID = re.compile(r"^[\w-]+#\w+$")  # z. B. paperless#1114
HEAD_READ = 32 * 1024


def source_entries(value) -> list:
    """Einträge eines Quellen-Felds (Liste oder Text mit Kommas)."""
    items = value if isinstance(value, list) else str(value or "").split(",")
    out = []
    for x in items:
        x = str(x or "").strip().strip("\"'").strip()
        if x:
            out.append(x)
    return out


def is_path_like(entry: str) -> bool:
    """Sieht wie ein Pfad im Tresor aus: enthält „/“ oder endet auf eine Dateiendung; keine Adresse (://),
    kein Verweis wie „paperless#12“, kein Wikilink, kein Satz mit Leerzeichen ohne Endung."""
    e = entry.strip()
    if not e or "://" in e or e.startswith("[[") or _REF_ID.match(e) or e.startswith("mailto:"):
        return False
    ends = bool(_EXT.search(e)) or e.endswith("/")
    if " " in e and not ends:
        return False
    return "/" in e or bool(_EXT.search(e))


def resolve_source(root, note_rel: str, entry: str):
    """Sucht den Pfad vom Ordner der Notiz aufwärts bis zur Tresor-Wurzel. Rückgabe: Pfad relativ zur Wurzel
    oder None (nicht gefunden). Pfade außerhalb des Tresors gelten als nicht gefunden."""
    from pathlib import Path, PurePosixPath
    root = Path(root)
    e = entry.split("#", 1)[0].strip()
    if not e:
        return None
    try:
        base_root = root.resolve()
    except OSError:
        return None
    if e.startswith("/"):
        bases = [PurePosixPath("")]
        e = e.lstrip("/")
    else:
        parent = PurePosixPath(_nfc(note_rel)).parent
        bases = [parent, *parent.parents]
    for base in bases:
        cand = root / str(base) / e if str(base) not in ("", ".") else root / e
        try:
            if cand.exists():
                real = cand.resolve()
                if real == base_root or base_root in real.parents:
                    return real.relative_to(base_root).as_posix()
        except (OSError, ValueError):
            continue
    return None


def dead_sources(db, root, field: str, skip=frozenset()) -> dict:
    """Pfade im Quellen-Feld, die es im Tresor nicht gibt. Liest dafür nur den Kopf der betroffenen Notizen."""
    from pathlib import Path
    if not field or root is None:
        return {"count": 0, "items": [], "off": not field}
    out = []
    rows = _rows(db, "SELECT n.id, n.title, n.path FROM notes n JOIN props p ON p.note_id = n.id WHERE p.key = ?",
                 (field.casefold(),))
    for nid, title, rel in rows:
        if nid in skip:
            continue
        try:
            with open(Path(root) / rel, "rb") as fh:
                head = fh.read(HEAD_READ).decode("utf-8", errors="replace")
        except OSError:
            continue
        fm, _, _ = parse_frontmatter(head.lstrip("\ufeff"))
        for entry in source_entries(fm.get(field.casefold())):
            if is_path_like(entry) and resolve_source(root, rel, entry) is None:
                out.append({"id": nid, "title": title, "source": entry[:ITEM_MAX]})
    out.sort(key=lambda n: (_sort_key(n["title"]), n["id"], n["source"]))
    res = _limit(out)
    res["off"] = False
    return res


GRACE_SECONDS = 86_400  # Statusdatei darf einen Tag neuer sein, ohne gemeldet zu werden
_ALNUM = re.compile(r"[\W_]+")


def _loose(s: str) -> str:
    return _ALNUM.sub("", _nfc(s).casefold())


def flow(db, v, skip=frozenset()) -> dict:
    """Projektwissen nicht nachgeführt (Stufe 8b): je Projektordner mit Statusdatei die Brain-Seiten außerhalb
    der Projekte, die in den Ordner verweisen oder den Projektnamen im Titel tragen. Gemeldet wird, wenn es
    keine solche Seite gibt oder die Statusdatei mehr als einen Tag neuer ist als die neueste davon."""
    status = _nfc(getattr(v, "status_file", "") or "").casefold()
    pdir = _nfc(getattr(v, "project_dir", "") or "").strip("/")
    if not status or not pdir:
        return {"count": 0, "items": [], "off": True}
    notes = _rows(db, "SELECT id, path, title, mtime FROM notes")
    prefix = pdir + "/"
    by_id = {nid: (path, title, mtime or 0) for nid, path, title, mtime in notes}
    outside = {nid for nid, (path, _, _) in by_id.items() if not _nfc(path).startswith(prefix) and nid not in skip}
    edges = _rows(db, "SELECT source, target FROM edges")
    out = []
    for nid, (path, title, mtime) in sorted(by_id.items()):
        p = _nfc(path)
        if not p.startswith(prefix) or p.rsplit("/", 1)[-1].casefold() != status:
            continue
        folder = p.rsplit("/", 1)[0]
        if folder == pdir:
            continue  # Statusdatei direkt im Projekte-Ordner gehört zu keinem Projekt
        name = folder.rsplit("/", 1)[-1]
        inside = {i for i, (q, _, _) in by_id.items() if _nfc(q).startswith(folder + "/")}
        pages = {s for s, t in edges if t in inside and s in outside}
        key = _loose(name)
        if len(key) >= 4:
            pages |= {i for i in outside if key in _loose(by_id[i][1]) or (len(_loose(by_id[i][1])) >= 4
                                                                         and _loose(by_id[i][1]) in key)}
        plist = sorted(({"id": i, "title": by_id[i][1], "mtime": by_id[i][2]} for i in pages),
                       key=lambda x: (-x["mtime"], x["id"]))
        newest = plist[0]["mtime"] if plist else 0
        if not plist:
            kind = "no_page"
        elif mtime - newest > GRACE_SECONDS:
            kind = "older"
        else:
            continue
        out.append({"id": nid, "title": name, "folder": folder, "status_mtime": mtime, "kind": kind,
                    "days": int((mtime - newest) // 86_400) if plist else 0, "pages": plist[:ITEMS_MAX]})
    out.sort(key=lambda x: (_sort_key(x["title"]), x["folder"]))
    res = _limit(out)
    res["off"] = False
    return res


def all_lists(db, v, today: date, root=None) -> dict:
    """Alle Prüfungen für die Seite Pflege und die Kacheln. v: VaultConfig. root: Tresor-Ordner (für Quellen)."""
    skip = skipped_ids(db, v)
    return {
        "duplicates": duplicates(db, skip),
        "missing": missing_fields(db, v.care_required, skip),
        "stale": stale(db, v.care_updated_field, v.care_stale_months, today, skip),
        "empty": empty(db, skip),
        "conflicts": conflicts(db, v.care_conflict_word, skip),
        "thin": thin(db, v.care_thin_chars, v.care_thin_mentions, skip),
        "sources": dead_sources(db, root, v.care_sources_field, skip),
        "flow": flow(db, v, skip),
    }


# --- Ausgeblendete Funde (Stufe 8b, a) ---------------------------------------------------------
def hide_key(kind: str, item: dict) -> str:
    """Schlüssel eines Fundes für „Ausblenden“ (in ui-state.json als „Art|Schlüssel“)."""
    if kind == "duplicates":
        return "t:" + _nfc(item.get("title", "")).casefold().strip()
    if kind in ("broken", "ambiguous"):
        return f"{item.get('id', '')}→{item.get('target', '')}"
    if kind == "missing_pages":
        return _target_key(item.get("target", ""))
    if kind == "sources":
        return f"{item.get('id', '')}→{item.get('source', '')}"
    if kind == "conflicts":
        return f"{item.get('id', '')}#{item.get('heading', '')}"
    if kind == "flow":
        return item.get("folder", "")
    return item.get("id", "")


def apply_hidden(lists: dict, hidden) -> dict:
    """Nimmt ausgeblendete Funde aus den Listen und zählt sie (Feld „hidden“). Ändert die Eingabe nicht."""
    hidden = set(hidden or ())
    out = {}
    for kind, data in lists.items():
        if not isinstance(data, dict) or "items" not in data:
            out[kind] = data
            continue
        mine = {h.split("|", 1)[1] for h in hidden if h.startswith(kind + "|")}
        keep = [it for it in data["items"] if hide_key(kind, it) not in mine]
        n = len(data["items"]) - len(keep)
        new = dict(data)
        new["items"] = keep
        new["count"] = max(0, data.get("count", 0) - n)
        new["hidden"] = n
        for it in keep:
            it["hide"] = hide_key(kind, it)
        out[kind] = new
    return out
