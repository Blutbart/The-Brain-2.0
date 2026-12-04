"""Daten-Schicht für die Oberfläche. Ohne HTTP: jede Funktion liefert dict/list oder wirft ApiError."""
import html
import json
import mimetypes
import re
import os
import posixpath
import threading
import time
import unicodedata
from dataclasses import asdict
from pathlib import Path
from urllib.parse import quote

from . import config, state
from .indexer import run_index
from .note import parse_note
from .render import RenderContext, esc, render_markdown
from .layout import SHAPES as LAYOUT_SHAPES
from .layout import VERSION as LAYOUT_VERSION
from .layout import compute_layout
from .store import (MARK_END, MARK_START, asset_count, asset_exists, asset_paths, backlinks, list_notes,
                    load_link_index, note_meta, note_paths, outlinks, schema_version, search)

STALE = "Notiz nicht mehr vorhanden, bitte neu einlesen."
REINDEX_HINT = "Der Tresor ist noch nicht (oder mit einer älteren Version) eingelesen. Bitte neu einlesen."
CONTENT_TYPES = {
    ".png": "image/png", ".jpg": "image/jpeg", ".jpeg": "image/jpeg", ".gif": "image/gif",
    ".webp": "image/webp", ".svg": "image/svg+xml", ".heic": "image/heic", ".pdf": "application/pdf",
}


class ApiError(Exception):
    def __init__(self, status: int, message: str):
        super().__init__(message)
        self.status = status
        self.message = message


def _nfc(s: str) -> str:
    return unicodedata.normalize("NFC", s)


def sort_key(s: str) -> tuple:
    """Sortierung wie im Finder: Groß/Klein egal, Umlaute bei ihrem Grundbuchstaben (Ö bei O)."""
    base = "".join(ch for ch in unicodedata.normalize("NFD", s) if not unicodedata.combining(ch))
    return (base.casefold(), s)


def _vault(home, vault_id: str) -> config.VaultConfig:
    try:
        return config.get_vault(home, vault_id)
    except KeyError as e:
        raise ApiError(404, e.args[0]) from None
    except ValueError as e:
        raise ApiError(500, str(e)) from None


def _db(home, vault_id: str) -> Path:
    return Path(home) / "vaults" / vault_id / "index.sqlite"


def _report(home, vault_id: str):
    f = Path(home) / "vaults" / vault_id / "report.json"
    try:
        return json.loads(f.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None


def _vault_dict(home, v: config.VaultConfig) -> dict:
    return {
        "id": v.id, "name": v.name, "path": v.path, "exclude": list(v.exclude),
        "cluster_depth": v.cluster_depth, "cluster_min_size": v.cluster_min_size,
        "cluster_mode": v.cluster_mode, "catalog": bool(v.catalog_path), "indexed": schema_version(_db(home, v.id)) > 0,
        "report": _report(home, v.id), "watch": v.watch,
        **{k: getattr(v, k) for k in config.FOLDER_KEYS},
        **{k: getattr(v, k) for k in STAGE5_KEYS},
        **{k: (list(getattr(v, k)) if isinstance(getattr(v, k), list) else getattr(v, k)) for k in STAGE7_KEYS},
        **{k: (list(getattr(v, k)) if isinstance(getattr(v, k), list) else getattr(v, k)) for k in config.STAGE8B_KEYS},
    }


def list_vaults(home) -> list:
    try:
        return [_vault_dict(home, v) for v in config.load_registry(home)]
    except ValueError as e:
        raise ApiError(500, str(e)) from None


def add_vault(home, path, name=None, catalog: bool = True) -> dict:
    if not isinstance(path, str) or not path.strip():
        raise ApiError(400, "Bitte einen Ordner angeben.")
    try:
        v = config.add_vault(home, Path(path.strip()), name or None, catalog=bool(catalog))
    except ValueError as e:
        raise ApiError(400, str(e)) from None
    reindex(home, v.id, force=True)
    return _vault_dict(home, v)


STAGE5_KEYS = ("review_field", "daily_dir", "pdf_search", "backup", "backup_keep", "ocr")
STAGE7_KEYS = ("care_required", "care_updated_field", "care_stale_months", "care_conflict_word", "comment_dir",
               "check_max")
_UPDATE_KEYS = ("name", "exclude", "cluster_depth", "cluster_min_size", "catalog", "cluster_mode", "watch",
                *config.FOLDER_KEYS, *STAGE5_KEYS, *STAGE7_KEYS)


def update_vault(home, vault_id: str, changes: dict) -> dict:
    if not isinstance(changes, dict):
        raise ApiError(400, "Ungültige Änderung.")
    kw = {k: changes[k] for k in _UPDATE_KEYS if k in changes}
    s8 = {k: changes[k] for k in config.STAGE8B_KEYS if k in changes}
    if s8:
        kw["stage8b"] = s8
    try:
        v = config.update_vault(home, vault_id, **kw)
    except KeyError as e:
        raise ApiError(404, e.args[0]) from None
    except (ValueError, TypeError, AttributeError) as e:
        raise ApiError(400, str(e)) from None
    return _vault_dict(home, v)


def remove_vault(home, vault_id: str) -> None:
    from . import pdftext
    try:
        config.remove_vault(home, vault_id)
    except KeyError as e:
        raise ApiError(404, e.args[0]) from None
    pdftext.remove(home, vault_id)
    _last_run.pop((str(home), vault_id), None)
    with _locks_guard:
        _progress.pop((str(home), vault_id), None)


_locks: dict = {}
_last_run: dict = {}
_progress: dict = {}  # (home, vault_id) -> {"running", "done", "total"}
_gen: dict = {}  # (home, vault_id) -> Zahl der erfolgreichen Einlese-Läufe (die Oberfläche merkt so Änderungen)
_locks_guard = threading.Lock()


def progress_view(home, vault_id: str) -> dict:
    """Stand des Einlesens für die Fortschrittsanzeige."""
    _vault(home, vault_id)
    with _locks_guard:
        p = _progress.get((str(home), vault_id))
        out = dict(p) if p else {"running": False, "done": 0, "total": 0}
        out["gen"] = _gen.get((str(home), vault_id), 0)
        return out


def reindex(home, vault_id: str, *, clock=time.monotonic, min_interval: float = 30.0, force: bool = False) -> dict:
    _vault(home, vault_id)
    key = (str(home), vault_id)
    with _locks_guard:
        lock = _locks.setdefault(key, threading.Lock())
    now = clock()
    last = _last_run.get(key)
    if not force and last is not None and 0 <= now - last < min_interval:
        return {"skipped": True, "reason": "Gerade erst eingelesen."}
    if not lock.acquire(blocking=False):
        return {"skipped": True, "reason": "Einlesen läuft bereits."}
    def progress(done: int, total: int) -> None:
        with _locks_guard:
            _progress[key] = {"running": True, "done": done, "total": total}

    with _locks_guard:
        old = _progress.get(key) or {}
        _progress[key] = {"running": True, "done": 0, "total": old.get("total", 0)}
    try:
        try:
            report = run_index(home, vault_id, progress=progress)
        except (OSError, ValueError) as e:
            raise ApiError(500, f"Einlesen fehlgeschlagen: {e}") from None
        data = asdict(report)
        f = Path(home) / "vaults" / vault_id / "report.json"
        tmp = f.with_suffix(".tmp")
        tmp.write_text(json.dumps(data, ensure_ascii=False, indent=1, sort_keys=True), encoding="utf-8")
        os.replace(tmp, f)
        _last_run[key] = now
        with _locks_guard:
            _gen[key] = _gen.get(key, 0) + 1
        _pdf_later(home, vault_id)
        return {"skipped": False, "report": data}
    finally:
        with _locks_guard:
            if key in _progress:
                _progress[key]["running"] = False
        lock.release()


# PDF-Text im Hintergrund nachlesen (nur mit Hülle). Ein Lauf je Tresor gleichzeitig; kommt währenddessen
# ein neuer Wunsch, läuft danach noch einer.
_pdf_state: dict = {}  # (home, vault_id) -> "running" | "again"
PDF_RUNNER = None      # für Tests ersetzbar; None = Hülle aus THEBRAIN_PDF_HELPER


def _pdf_later(home, vault_id: str) -> None:
    from . import pdftext
    runner = PDF_RUNNER or pdftext.default_runner()
    if runner is None:
        return
    key = (str(home), vault_id)
    with _locks_guard:
        if key in _pdf_state:
            _pdf_state[key] = "again"
            return
        _pdf_state[key] = "running"

    def run():
        import logging
        try:
            while True:
                try:
                    v = config.get_vault(home, vault_id)
                    if v.pdf_search or v.ocr:
                        assets = asset_paths(_db(home, vault_id), 10**6)
                        pdfs = [p for p in assets if p.lower().endswith(".pdf")] if v.pdf_search else []
                        images = [p for p in assets if p.lower().endswith(pdftext.IMAGE_EXT)]
                        pdftext.update(home, vault_id, Path(v.path), pdfs, runner, ocr=v.ocr, image_paths=images)
                except Exception:
                    logging.getLogger("thebrain").exception("PDF-Text für %s fehlgeschlagen", vault_id)
                with _locks_guard:
                    if _pdf_state.get(key) == "again":
                        _pdf_state[key] = "running"
                        continue
                    _pdf_state.pop(key, None)
                    return
        except BaseException:
            with _locks_guard:
                _pdf_state.pop(key, None)
            raise
    threading.Thread(target=run, daemon=True).start()


def _require_index(home, vault_id: str) -> Path:
    db = _db(home, vault_id)
    if schema_version(db) == 0:
        raise ApiError(409, REINDEX_HINT)
    return db


def tree_view(home, vault_id: str) -> dict:
    v = _vault(home, vault_id)
    db = _require_index(home, vault_id)
    root = {"name": v.name, "path": "", "folders": {}, "notes": []}
    for n in list_notes(db):
        parts = n["id"].split("/")
        node = root
        for k, part in enumerate(parts[:-1]):
            node = node["folders"].setdefault(part, {"name": part, "path": "/".join(parts[:k + 1]),
                                                     "folders": {}, "notes": []})
        node["notes"].append({"id": n["id"], "title": n["title"]})

    def finish(node):
        folders = sorted(node["folders"].values(), key=lambda f: sort_key(f["name"]))
        return {"name": node["name"], "path": node["path"], "folders": [finish(f) for f in folders],
                "notes": sorted(node["notes"], key=lambda x: (sort_key(x["title"]), x["id"]))}
    out = finish(root)
    prefix = v.inbox_dir.rstrip("/") + "/"
    out["inbox_count"] = sum(1 for n in list_notes(db) if n["id"].startswith(prefix))
    return out


def _disk_path(root: Path, rel: str):
    """Findet die Datei auf der Platte, auch wenn sie dort in NFD steht (Linux). None, wenn nicht da."""
    direct = root / rel
    if direct.exists() or direct.is_symlink():
        return direct
    cur = root
    for part in rel.split("/"):
        try:
            names = os.listdir(cur)
        except OSError:
            return None
        match = next((x for x in names if _nfc(x) == part), None)
        if match is None:
            return None
        cur = cur / match
    return cur


def _inside(root: Path, p: Path) -> bool:
    real_root = os.path.realpath(root)
    real = os.path.realpath(p)
    return real == real_root or real.startswith(real_root + os.sep)


def _has_symlink(root: Path, p: Path) -> bool:
    cur = p
    while cur != root and cur != cur.parent:
        if cur.is_symlink():
            return True
        cur = cur.parent
    return False


def _prop_text(v) -> str:
    if isinstance(v, list):
        return ", ".join(str(x) for x in v)
    return str(v)


def _read_note(home, vault_id: str, note_id: str):
    """Liest die Notiz frisch von der Platte: (Datenbank, Metadaten, Notiz). 404, wenn sie fehlt."""
    v = _vault(home, vault_id)
    db = _require_index(home, vault_id)
    meta = note_meta(db, _nfc(note_id or ""))
    if meta is None:
        raise ApiError(404, STALE)
    root = Path(v.path)
    p = _disk_path(root, meta["path"])
    if p is None or not p.is_file() or _has_symlink(root, p) or not _inside(root, p):
        raise ApiError(404, STALE)
    try:
        raw = p.read_bytes()
    except OSError:
        raise ApiError(404, STALE) from None
    return db, meta, parse_note(meta["path"], raw, v.title_keys, v.tag_keys, review_key=v.review_field)


def _render(db: Path, vault_id: str, note, home=None):
    ctx = RenderContext(source_id=note.id, links=load_link_index(db),
                        file_base=f"/api/v/{quote(vault_id, safe='')}/file/",
                        paperless_url=_paperless_base(home) if home is not None else "")
    return render_markdown(note.body, ctx, first_line=note.body_line)


def _paperless_base(home) -> str:
    """Adresse von Paperless, wenn eingeschaltet (für Verweise in Notizen, K5)."""
    from . import paperless
    s = paperless.load_settings(home)
    return s["url"] if s["enabled"] else ""


WORDS_PER_MINUTE = 200


def reading_minutes(words: int) -> int:
    """Lesezeit in Minuten bei 200 Wörtern pro Minute, aufgerundet, mindestens 1."""
    return max(1, -(-max(0, words) // WORDS_PER_MINUTE))


def wikilink_for(note_id: str, all_ids) -> str:
    """[[Name]]; gibt es den Namen mehrfach (Groß/Klein egal), [[Pfad/Name]]."""
    name = posixpath.basename(note_id)
    low = name.casefold()
    same = sum(1 for i in all_ids if posixpath.basename(i).casefold() == low)
    return f"[[{name}]]" if same <= 1 else f"[[{note_id}]]"


def note_view(home, vault_id: str, note_id: str) -> dict:
    db, _, note = _read_note(home, vault_id, note_id)
    r = _render(db, vault_id, note, home)
    v = _vault(home, vault_id)
    return {
        "words": note.words, "minutes": reading_minutes(note.words),
        "abs_path": str(Path(v.path) / note.path),
        "link": wikilink_for(note.id, (n["id"] for n in list_notes(db))),
        "id": note.id, "title": note.title, "path": note.path, "folder": posixpath.dirname(note.path),
        "tags": note.tags, "properties": [[k, _prop_text(val)] for k, val in note.frontmatter.items()],
        "html": r.html, "headings": [list(h) for h in r.headings], "backlinks": backlinks(db, note.id),
        "warnings": note.warnings + r.warnings,
        "review": note.review, "review_field": v.review_field, "fp": _note_fp(v, note.path),
        "daily": _is_daily(v, note.path), "tasks": [list(x) for x in note.tasks],
        "sources": _note_sources(db, v, note), "sources_field": v.care_sources_field,
        **_note_updated(v, note),
    }


def _note_sources(db: Path, v, note) -> list:
    """Stufe 8b (b): Einträge des Quellen-Felds für den Leser. kind: note (öffnen), file (Anhang öffnen),
    found (gibt es, aber nicht eingelesen, z. B. Ordner), missing (fehlt), text (kein Pfad)."""
    from . import care
    field = (v.care_sources_field or "").casefold()
    if not field or field not in note.frontmatter:
        return []
    root, out = Path(v.path), []
    for e in care.source_entries(note.frontmatter.get(field))[:50]:
        if not care.is_path_like(e):
            out.append({"text": e, "kind": "text"})
            continue
        rel = care.resolve_source(root, note.path, e)
        if rel is None:
            out.append({"text": e, "kind": "missing"})
        elif rel.lower().endswith(".md") and note_meta(db, rel[:-3]) is not None:
            out.append({"text": e, "kind": "note", "id": rel[:-3]})
        elif asset_exists(db, rel):
            out.append({"text": e, "kind": "file", "path": rel})
        else:
            out.append({"text": e, "kind": "found", "path": rel})
    return out


def _note_updated(v, note) -> dict:
    """Für den Hinweis „veraltet“ (K6): Datum aus dem Feld und Frist. „Heute“ rechnet die Oberfläche."""
    from . import care
    d = care.parse_date(note.props.get((v.care_updated_field or "").casefold())) if v.care_updated_field else None
    return {"updated": d.isoformat() if d else "", "updated_field": v.care_updated_field,
            "stale_months": v.care_stale_months}


_DAILY_NAME = re.compile(r"^\d{4}-\d{2}-\d{2}\.md$", re.IGNORECASE)


def _is_daily(v, rel: str) -> bool:
    """Tagesnotiz: Name JJJJ-MM-TT.md im Ordner der Tagesnotizen (leer = Posteingang)."""
    folder = v.daily_dir or v.inbox_dir
    return posixpath.dirname(rel) == (folder or "") and bool(_DAILY_NAME.match(posixpath.basename(rel)))


def _note_fp(v, rel: str) -> str:
    from . import vaultwrite
    p = _disk_path(Path(v.path), rel)
    try:
        return vaultwrite.fingerprint(p) if p is not None else ""
    except OSError:
        return ""


PDF_HITS = 8


def _snip(text: str) -> str:
    return esc(text).replace(MARK_START, "<mark>").replace(MARK_END, "</mark>")


def search_view(home, vault_id: str, q: str, limit: int = 20) -> list:
    """Notizen zuerst, danach PDF-Seiten (kind "pdf", wenn eingeschaltet und ausgelesen)."""
    from . import pdftext
    v = _vault(home, vault_id)
    db = _require_index(home, vault_id)
    out = []
    for h in search(db, q or "", limit=limit):
        out.append({"kind": "note", "id": h["id"], "title": h["title"], "folder": posixpath.dirname(h["id"]),
                    "snippet_html": _snip(h["snippet"])})
    if v.pdf_search or v.ocr:
        for h in pdftext.search(home, vault_id, q or "", limit=PDF_HITS):
            if not asset_exists(db, h["path"]):
                continue
            if h["kind"] == "image":
                if not v.ocr:
                    continue
                out.append({"kind": "image", "path": h["path"], "title": posixpath.basename(h["path"]),
                            "folder": posixpath.dirname(h["path"]), "snippet_html": _snip(h["snippet"]),
                            "note": _note_with_asset(db, h["path"])})
                continue
            if not v.pdf_search:
                continue
            out.append({"kind": "pdf", "path": h["path"], "page": h["page"], "title": posixpath.basename(h["path"]),
                        "folder": posixpath.dirname(h["path"]), "snippet_html": _snip(h["snippet"]),
                        "ocr": h["ocr"]})
    return out


def _note_with_asset(db: Path, path: str) -> str:
    """Notiz, die das Bild einbindet (falls über den Dateinamen im Text zu finden), sonst ""."""
    import sqlite3
    name = posixpath.basename(path)
    words = re.findall(r"\w+", posixpath.splitext(name)[0])
    if not words:
        return ""
    try:
        con = sqlite3.connect(f"file:{Path(db).as_posix()}?mode=ro", uri=True)
    except sqlite3.Error:
        return ""
    try:
        q = '"' + " ".join(words) + '"'
        for (nid,) in con.execute("SELECT id FROM notes_fts WHERE notes_fts MATCH ? LIMIT 20", ("body:" + q,)):
            row = con.execute("SELECT body FROM notes_fts WHERE id = ?", (nid,)).fetchone()
            if row and name in (row[0] or ""):
                return nid
    except sqlite3.Error:
        return ""
    finally:
        con.close()
    return ""


def home_view(home, vault_id: str) -> dict:
    v = _vault(home, vault_id)
    f = Path(home) / "vaults" / vault_id / "graph.json"
    try:
        g = json.loads(f.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {"name": v.name, "indexed": False, "stats": None, "clusters": []}
    by_cluster: dict = {}
    for n in g.get("nodes", []):
        by_cluster.setdefault(n["cluster"], []).append(n)
    clusters = []
    for c in g.get("clusters", []):
        top = sorted(by_cluster.get(c["id"], []), key=lambda n: (-n["in"], n["title"].casefold(), n["id"]))[:8]
        clusters.append({"id": c["id"], "label": c["label"], "count": c["count"],
                         "top": [{"id": n["id"], "title": n["title"], "in": n["in"]} for n in top]})
    clusters.sort(key=lambda c: (-c["count"], c["label"].casefold()))
    return {"name": v.name, "indexed": True, "stats": g.get("stats"), "clusters": clusters}


# --- Überblick: Wolke, Vorschau, Schichten --------------------------------------
EXCERPT_MAX = 280
TOP_TAGS = 6
INSTRUCTION_FILES = {"claude.md": "claude_md", "agents.md": "agents_md", "skill.md": "skills"}
TEMPLATE_WORDS = ("vorlage", "template")
LIST_MAX = 500  # Listen „ins Leere“ und „ohne Rückverweis“ in den Schichten
_P_BLOCK = re.compile(r"<p(?: data-l=\"\d+\")?>(.*?)</p>", re.S)
_ANY_TAG = re.compile(r"<[^>]*>")


def _load_json(f: Path):
    try:
        return json.loads(f.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None


def _graph(home, vault_id: str):
    g = _load_json(Path(home) / "vaults" / vault_id / "graph.json")
    return g if isinstance(g, dict) and isinstance(g.get("nodes"), list) else None


_SHAPE_CACHE: dict = {}  # (Tresor, Form) -> (Stand der graph.json, Anordnung); nur im Speicher


def _shaped_layout(home, vault_id: str, g: dict, shape: str) -> dict:
    """Anordnung für die anderen Formen der Wolke: abgeleitet aus graph.json, nie gespeichert, im Speicher
    gemerkt, solange sich graph.json nicht ändert."""
    try:
        st = (Path(home) / "vaults" / vault_id / "graph.json").stat()
        stamp = (st.st_mtime_ns, st.st_size)
    except OSError:
        stamp = None
    key = (str(home), vault_id, shape)
    hit = _SHAPE_CACHE.get(key)
    if hit and stamp is not None and hit[0] == stamp:
        return hit[1]
    lay = compute_layout(g, shape)
    if stamp is not None:
        if len(_SHAPE_CACHE) > 32:
            _SHAPE_CACHE.clear()
        _SHAPE_CACHE[key] = (stamp, lay)
    return lay


def overview_view(home, vault_id: str, shape: str = "ring") -> dict:
    """Alles, was die Wolke zum Zeichnen braucht. Kanten als Index-Paare in die Knotenliste.
    shape: Form der Wolke (ring, band, brain, constellation); unbekannte Werte gelten als ring."""
    v = _vault(home, vault_id)
    g = _graph(home, vault_id)
    if g is None:
        return {"indexed": False, "name": v.name}
    if shape not in LAYOUT_SHAPES:
        shape = "ring"
    lay = None
    if shape == "ring":
        lay = _load_json(Path(home) / "vaults" / vault_id / "layout.json")
        if not isinstance(lay, dict) or lay.get("version") != LAYOUT_VERSION:
            lay = compute_layout(g)  # Index aus einer älteren Version ohne layout.json
    else:
        lay = _shaped_layout(home, vault_id, g, shape)
    c_index = {c["id"]: k for k, c in enumerate(lay["clusters"])}
    pos = {n["id"]: n for n in lay["nodes"]}
    nodes, n_index = [], {}
    for n in sorted(g["nodes"], key=lambda n: n["id"]):
        p = pos.get(n["id"])
        if p is None or n["cluster"] not in c_index:
            continue
        n_index[n["id"]] = len(nodes)
        nodes.append({"id": n["id"], "title": n["title"], "c": c_index[n["cluster"]], "in": n["in"],
                      "x": p["x"], "y": p["y"], "s": p["s"]})
    edges = [[n_index[s], n_index[t]] for s, t in g.get("edges", []) if s in n_index and t in n_index]
    out = {"indexed": True, "name": v.name, "stats": g.get("stats"), "center_r": lay["center_r"],
           "clusters": lay["clusters"], "nodes": nodes, "edges": edges, "shape": shape}
    for k in ("sat_r", "outline", "name_y"):
        if k in lay:
            out[k] = lay[k]
    return out


SATELLITE_HOME = None  # für Tests ersetzbar (Benutzerordner); None = echter Benutzerordner


def satellites_view(home, vault_id: str) -> dict:
    """Stufe 8b (4): Skills und MCP-Server als Satelliten (nur Namen und Beschreibungen, nur gelesen)."""
    from . import satellites
    v = _vault(home, vault_id)
    items = satellites.discover(Path(v.path), SATELLITE_HOME, v.exclude)
    return {"items": items, "skills": sum(1 for i in items if i["kind"] == "skill"),
            "mcp": sum(1 for i in items if i["kind"] == "mcp")}


def growth_view(home, vault_id: str, today=None) -> dict:
    """Stufe 8b (3): Wissenszuwachs heute und der letzten 14 Tage (aus den Einlese-Läufen)."""
    from datetime import date
    from . import growth
    _vault(home, vault_id)
    return growth.view(home, vault_id, _db(home, vault_id), today or date.today())


def _excerpt(body_html: str) -> str:
    m = _P_BLOCK.search(body_html)
    raw = m.group(1) if m else body_html
    text = " ".join(html.unescape(_ANY_TAG.sub("", raw.replace("<br>", " "))).split())
    if len(text) <= EXCERPT_MAX:
        return text
    cut = text[:EXCERPT_MAX - 1]
    if " " in cut[EXCERPT_MAX // 2:]:
        cut = cut[:cut.rindex(" ")]
    return cut.rstrip(" ,;:") + "…"


def preview_view(home, vault_id: str, note_id: str) -> dict:
    """Kurzansicht für die Wolke: Anfang der Notiz als reiner Text und Verweise in beide Richtungen."""
    db, meta, note = _read_note(home, vault_id, note_id)
    body = _render(db, vault_id, note, home).html
    g = _graph(home, vault_id) or {}
    labels = {c["id"]: c["label"] for c in g.get("clusters", [])}
    return {"id": note.id, "title": note.title, "path": note.path,
            "cluster": labels.get(meta["cluster"], meta["cluster"]), "tags": note.tags,
            "excerpt": _excerpt(body), "out": outlinks(db, note.id), "back": backlinks(db, note.id)}


def orphans_view(home, vault_id: str) -> dict:
    """Notizen ohne Verweis darauf (Waisen), mit Zahl der Verweise heraus."""
    v = _vault(home, vault_id)
    g = _graph(home, vault_id)
    if g is None:
        return {"indexed": False, "name": v.name, "orphans": []}
    rows = sorted((n for n in g["nodes"] if n["in"] == 0), key=lambda n: (sort_key(n["title"]), n["id"]))
    return {"indexed": True, "name": v.name, "total": len(g["nodes"]),
            "orphans": [{"id": n["id"], "title": n["title"], "out": n.get("out", 0)} for n in rows]}


def note_file(home, vault_id: str, note_id: str) -> Path:
    """Geprüfter Pfad einer Notiz auf der Platte (für „Im Finder zeigen“)."""
    v = _vault(home, vault_id)
    db = _require_index(home, vault_id)
    meta = note_meta(db, _nfc(note_id or ""))
    if meta is None:
        raise ApiError(404, STALE)
    root = Path(v.path)
    p = _disk_path(root, meta["path"])
    if p is None or not p.is_file() or _has_symlink(root, p) or not _inside(root, p):
        raise ApiError(404, STALE)
    return p


def _instruction_lists(paths: list, titles: dict) -> dict:
    """Gefundene Anweisungen für Claude je Art: CLAUDE.md, AGENTS.md, SKILL.md und Dateien in Vorlagen-Ordnern."""
    out = {"claude_md": [], "agents_md": [], "skills": [], "templates": []}
    for path in paths:
        parts = path.split("/")
        nid = re.sub(r"\.md$", "", path, flags=re.IGNORECASE)
        entry = {"id": nid, "title": titles.get(nid, parts[-1]), "path": path}
        key = INSTRUCTION_FILES.get(parts[-1].casefold())
        if key:
            out[key].append(entry)
        if any(w in part.casefold() for part in parts[:-1] for w in TEMPLATE_WORDS):
            out["templates"].append(entry)
    return out


def _connections(home, runner) -> list:
    """Stand der Anbindungen; der Schlüssel wird nur nachgesehen, nie ausgelesen."""
    from . import keychain, prompt
    key = keychain.has_key(runner or keychain.run)
    model = prompt.load_settings(home).get("model") or prompt.DEFAULT_MODEL
    cc = claude_path(home, runner)
    ver = _claude_version(cc, runner) if cc else ""
    return [
        {"name": "Claude Code", "ok": bool(cc), "href": "#/einstellungen/claude",
         "status": (f"Gefunden: {cc}" + (f" (Version {ver})" if ver else "") + ". Für Einträge und Läufe im Hintergrund.")
         if cc else "Nicht gefunden. Pfad unter Einstellungen → Claude Code eintragen."},
        {"name": "Claude API", "ok": key, "href": "#/einstellungen/prompt",
         "status": f"Bereit für „Mit Claude schärfen“, Modell {model}." if key
         else "Wahlweise: ohne Schlüssel bleibt „Mit Claude schärfen“ aus."},
        {"name": "Schlüsselbund", "ok": key, "href": "#/einstellungen/prompt",
         "status": "Schlüssel hinterlegt (The Brain 2.0 – Claude API)." if key else "Kein Schlüssel hinterlegt."},
        _paperless_connection(home, runner),
        _calendar_connection(home),
    ]


_versions: dict = {}  # Pfad → Version von Claude Code (einmal je Kernlauf ermitteln)


def _claude_version(path: str, runner=None) -> str:
    from . import claude_code
    if path not in _versions:
        _versions[path] = claude_code.version(path, runner or claude_code.default_runner)
    return _versions[path]


def _care_lists(g: dict, skip=frozenset()) -> dict:
    """Betroffene Notizen für „ins Leere“, „mehrdeutig“ und „ohne Rückverweis“ ({count, items}, Listen höchstens
    LIST_MAX). skip: Kennungen, die die Pflege übergeht (Gebrauchsdateien, Pflege-Ausschlüsse; Stufe 8b)."""
    titles = {n["id"]: n["title"] for n in g["nodes"]}
    broken = [{"id": s, "title": titles.get(s, s), "target": t}
              for s, t in g.get("broken", []) if isinstance(s, str) and isinstance(t, str) and s not in skip]
    orphans = sorted((n for n in g["nodes"] if n["in"] == 0 and n["id"] not in skip),
                     key=lambda n: (sort_key(n["title"]), n["id"]))
    ambiguous = [{"id": a["source"], "title": titles.get(a["source"], a["source"]), "target": a.get("target", ""),
                  "chosen": a.get("chosen", ""), "candidates": a.get("candidates", [])[:20]}
                 for a in g.get("ambiguous", []) if isinstance(a, dict) and isinstance(a.get("source"), str)
                 and a["source"] not in skip]
    lim = lambda xs: {"count": len(xs), "items": xs[:LIST_MAX]}  # noqa: E731
    return {"broken": lim(broken), "orphans": lim([{"id": n["id"], "title": n["title"]} for n in orphans]),
            "ambiguous": lim(ambiguous)}


def _care_all(home, v, db: Path, g, today=None) -> dict:
    """Alle Pflege-Listen ohne Gebrauchsdateien, Pflege-Ausschlüsse und ausgeblendete Funde (Stufe 8b)."""
    from datetime import date
    from . import care, state
    out = care.all_lists(db, v, today or date.today(), Path(v.path))
    if g is not None:
        skip = care.skipped_ids(db, v)
        out.update(_care_lists(g, skip))
        titles = {n["id"]: n["title"] for n in g["nodes"]}
        out["missing_pages"] = care.missing_pages(g.get("broken", []), titles, v.care_missing_min, skip)
    hidden = state.load_state(home)["care_hidden"].get(v.id, [])
    return care.apply_hidden(out, hidden)


def _tag_lists(g: dict, top: list) -> dict:
    """Notizen je Tag (nur für die angezeigten häufigsten Tags), nach Titel sortiert."""
    want = {t for t, _ in top}
    out: dict = {t: [] for t in want}
    for n in g["nodes"]:
        for t in n.get("tags", []):
            if t in want:
                out[t].append(n)
    return {t: [{"id": n["id"], "title": n["title"]}
                for n in sorted(ns, key=lambda n: (sort_key(n["title"]), n["id"]))[:LIST_MAX]] for t, ns in out.items()}


def layers_view(home, vault_id: str, runner=None, today=None) -> dict:
    """Zusammenfassung für die Ansicht „Schichten“."""
    v = _vault(home, vault_id)
    g = _graph(home, vault_id)
    if g is None:
        return {"indexed": False, "name": v.name}
    db = _db(home, vault_id)
    ins: dict = {}
    tags: dict = {}
    for n in g["nodes"]:
        ins.setdefault(n["cluster"], []).append(n["in"])
        for t in n.get("tags", []):
            tags[t] = tags.get(t, 0) + 1
    clusters = [{"id": c["id"], "label": c["label"], "count": c["count"],
                 "in": sorted(ins.get(c["id"], []), reverse=True)} for c in g.get("clusters", [])]
    clusters.sort(key=lambda c: (-c["count"], c["label"].casefold(), c["id"]))
    stats = g.get("stats", {})
    top = [[t, k] for t, k in sorted(tags.items(), key=lambda x: (-x[1], x[0].casefold(), x[0]))[:TOP_TAGS]]
    titles = {n["id"]: n["title"] for n in g["nodes"]}
    ins_lists = _instruction_lists(note_paths(db), titles)
    struct = _care_all(home, v, db, g, today)
    lists = {k: x["items"] for k, x in struct.items()}
    lists.update(instructions=ins_lists, tags=_tag_lists(g, top), assets=asset_paths(db, LIST_MAX))
    return {
        "indexed": True,
        "clusters": clusters,
        "tags": top,
        "care": {"edges": stats.get("edges", 0), "assets": asset_count(db),
                 **{k: (None if x.get("off") else x["count"]) for k, x in struct.items()}},
        "instructions": {k: len(v) for k, v in ins_lists.items()},
        "connections": _connections(home, runner),
        "lists": lists,
        "base": {"name": v.name, "notes": stats.get("notes", len(g["nodes"])),
                 "clusters": stats.get("clusters", len(clusters))},
    }


def care_view(home, vault_id: str, today=None) -> dict:
    """Seite Pflege: alle Prüfungen mit Zahlen und Listen (nur gelesen, ändert nichts)."""
    v = _vault(home, vault_id)
    db = _require_index(home, vault_id)
    out = _care_all(home, v, db, _graph(home, vault_id), today)
    out["settings"] = {"required": list(v.care_required), "updated_field": v.care_updated_field,
                       "stale_months": v.care_stale_months, "conflict_word": v.care_conflict_word,
                       "comment_dir": v.comment_dir, "thin_chars": v.care_thin_chars,
                       "thin_mentions": v.care_thin_mentions, "missing_min": v.care_missing_min,
                       "sources_field": v.care_sources_field, "status_file": v.status_file,
                       "usage_files": list(v.usage_files), "care_exclude": list(v.care_exclude)}
    return out


def care_conflicts(home, vault_id: str) -> dict:
    """Sammelseite „Offene Widersprüche“ (V5)."""
    from . import care
    v = _vault(home, vault_id)
    db = _require_index(home, vault_id)
    res = care.conflicts(db, v.care_conflict_word)
    res["word"] = v.care_conflict_word
    return res


# --- Eigenes Bild für die Mitte ---------------------------------------------------
FIGURE_MAX = 2 * 1024 * 1024
FIGURE_TYPES = {"image/png": "figure.png", "image/svg+xml": "figure.svg"}
PNG_SIGNATURE = b"\x89PNG\r\n\x1a\n"


AVATAR_TYPES = {"image/png": "avatar.png", "image/jpeg": "avatar.jpg", "image/svg+xml": "avatar.svg"}


def _figure_kind(data: bytes) -> str:
    if data.startswith(PNG_SIGNATURE):
        return "image/png"
    if data.startswith(b"\xff\xd8\xff"):
        return "image/jpeg"
    head = data[3:] if data.startswith(b"\xef\xbb\xbf") else data
    head = head.lstrip()
    if head.startswith(b"<svg") or head.startswith(b"<?xml"):
        return "image/svg+xml"
    return ""


def _save_image(home, types: dict, content_type: str, data: bytes, wrong: str) -> str:
    """Speichert ein Bild aus der Oberfläche in app_home (nie im Tresor), höchstens 2 MB, Inhalt muss zum Typ passen."""
    ctype = (content_type or "").split(";")[0].strip().lower()
    if len(data) > FIGURE_MAX:
        raise ApiError(413, "Das Bild ist größer als 2 MB.")
    if ctype not in types or _figure_kind(data) != ctype:
        raise ApiError(400, wrong)
    home = Path(home)
    home.mkdir(parents=True, exist_ok=True)
    target = home / types[ctype]
    tmp = target.with_suffix(".tmp")
    tmp.write_bytes(data)
    os.replace(tmp, target)
    for name in types.values():
        if name != target.name:
            (home / name).unlink(missing_ok=True)
    return ctype


def _image_file(home, types: dict, missing: str):
    """(Pfad, Content-Type) eines gespeicherten Bildes oder 404."""
    for ctype, name in types.items():
        p = Path(home) / name
        if p.is_file() and not p.is_symlink():
            return p, ctype
    raise ApiError(404, missing)


def save_figure(home, content_type: str, data: bytes) -> dict:
    """Eigenes Bild als Figur (PNG oder SVG)."""
    ctype = _save_image(home, FIGURE_TYPES, content_type, data, "Bitte ein PNG- oder SVG-Bild wählen.")
    s = state.load_state(home)
    s["appearance"]["figure"] = "custom"
    state.save_state(home, s)
    return {"ok": True, "type": ctype}


def figure_file(home):
    return _image_file(home, FIGURE_TYPES, "Kein eigenes Bild hinterlegt.")


def delete_figure(home) -> dict:
    for name in FIGURE_TYPES.values():
        (Path(home) / name).unlink(missing_ok=True)
    s = state.load_state(home)
    s["appearance"]["figure"] = state.APPEARANCE["figure"][0]
    state.save_state(home, s)
    return {"ok": True}


def _set_avatar_flag(home, on: bool):
    s = state.load_state(home)
    s["profile"]["avatar"] = on
    state.save_state(home, s)


def save_avatar(home, content_type: str, data: bytes) -> dict:
    """Eigenes Profilbild (PNG, JPEG oder SVG)."""
    ctype = _save_image(home, AVATAR_TYPES, content_type, data, "Bitte ein PNG-, JPEG- oder SVG-Bild wählen.")
    _set_avatar_flag(home, True)
    return {"ok": True, "type": ctype}


def avatar_file(home):
    return _image_file(home, AVATAR_TYPES, "Kein Profilbild hinterlegt.")


def delete_avatar(home) -> dict:
    for name in AVATAR_TYPES.values():
        (Path(home) / name).unlink(missing_ok=True)
    _set_avatar_flag(home, False)
    return {"ok": True}


# --- Vorplanung -----------------------------------------------------------------------
def _plan_call(fn, *args, **kw):
    from . import plans, vaultwrite
    try:
        return fn(*args, **kw)
    except plans.NotAPlan as e:
        raise ApiError(403, str(e)) from None
    except vaultwrite.WriteConflict as e:
        raise ApiError(409, str(e) + " Bitte neu laden, deine Änderungen sind noch im Fenster.") from None
    except FileNotFoundError as e:
        raise ApiError(404, str(e) if str(e) else "Nicht gefunden.") from None
    except (ValueError, FileExistsError) as e:
        raise ApiError(400, str(e)) from None
    except OSError as e:
        raise ApiError(500, f"Dateifehler: {e.strerror or e}") from None


def plans_view(home, vault_id: str) -> dict:
    from . import plans
    v = _vault(home, vault_id)
    return {"folder": v.plan_dir, "plans": _plan_call(plans.list_plans, Path(v.path), v)}


def plan_create(home, vault_id: str, body, now=None) -> dict:
    from datetime import datetime
    from . import plans
    v = _vault(home, vault_id)
    title = body.get("title", "") if isinstance(body, dict) else ""
    if not isinstance(title, str):
        raise ApiError(400, "Ungültiger Titel.")
    return _plan_call(plans.create_plan, Path(v.path), v, title, now or datetime.now())


def plan_view(home, vault_id: str, plan_id: str) -> dict:
    from . import plans
    v = _vault(home, vault_id)
    return _plan_call(plans.load_plan, Path(v.path), v, plan_id)


def plan_save(home, vault_id: str, plan_id: str, body) -> dict:
    from . import plans
    v = _vault(home, vault_id)
    if not isinstance(body, dict) or not isinstance(body.get("fp"), str):
        raise ApiError(400, "Ungültige Anfrage.")
    return _plan_call(plans.save_plan, Path(v.path), v, plan_id, body.get("blocks"), body["fp"],
                      title=body.get("title"), status=body.get("status"))


def plan_add_image(home, vault_id: str, plan_id: str, data: bytes) -> dict:
    from . import plans
    v = _vault(home, vault_id)
    return _plan_call(plans.add_image, Path(v.path), v, plan_id, data)


def plan_image(home, vault_id: str, plan_id: str, name: str):
    from . import plans
    v = _vault(home, vault_id)
    return _plan_call(plans.image_path, Path(v.path), v, plan_id, name)


# --- Schnellerfassung -----------------------------------------------------------------
CAPTURE_MAX_BODY = 30 * 1024 * 1024


def capture_note(home, vault_id: str, body, now=None) -> dict:
    """Body: {"text": str, "images": [base64, …]}. now ist für Tests einstellbar."""
    import base64
    import binascii
    from datetime import datetime
    from . import capture
    from . import vaultwrite
    v = _vault(home, vault_id)
    if not isinstance(body, dict) or not isinstance(body.get("text", ""), str):
        raise ApiError(400, "Ungültige Anfrage.")
    raw = body.get("images") or []
    if not isinstance(raw, list):
        raise ApiError(400, "Ungültige Anfrage.")
    try:
        images = [base64.b64decode(x, validate=True) for x in raw if isinstance(x, str)]
    except (binascii.Error, ValueError):
        raise ApiError(400, "Ein Bild ist beschädigt.") from None
    if len(images) != len(raw):
        raise ApiError(400, "Ungültige Anfrage.")
    try:
        return capture.capture(Path(v.path), v, body.get("text", ""), images, now or datetime.now())
    except (ValueError, FileExistsError) as e:
        raise ApiError(400, str(e)) from None
    except vaultwrite.WriteConflict as e:
        raise ApiError(409, str(e)) from None
    except OSError as e:
        raise ApiError(500, f"Speichern fehlgeschlagen: {e.strerror or e}") from None


def resolve_file(home, vault_id: str, rel_path: str):
    v = _vault(home, vault_id)
    rel = _nfc(rel_path or "")
    not_found = ApiError(404, "Datei nicht gefunden.")
    if (not rel or rel.startswith("/") or "\\" in rel or "\x00" in rel
            or ".." in rel.split("/") or "" in rel.split("/")):
        raise not_found
    if not asset_exists(_db(home, vault_id), rel):
        raise not_found
    root = Path(v.path)
    p = _disk_path(root, rel)
    if p is None or not p.is_file() or _has_symlink(root, p) or not _inside(root, p):
        raise not_found
    ext = posixpath.splitext(rel)[1].lower()
    return p, CONTENT_TYPES.get(ext) or mimetypes.guess_type(rel)[0] or "application/octet-stream"


# --- Prompt-Generator -----------------------------------------------------------------
def _prompt_call(fn, *args, **kw):
    from . import claude_api, keychain, prompt
    try:
        return fn(*args, **kw)
    except prompt.HandoffError as e:
        raise ApiError(500, str(e)) from None
    except LookupError as e:
        raise ApiError(404, str(e)) from None
    except FileNotFoundError as e:
        raise ApiError(404, str(e) or "Nicht gefunden.") from None
    except ValueError as e:
        raise ApiError(400, str(e)) from None
    except keychain.KeychainError as e:
        raise ApiError(409, str(e)) from None
    except claude_api.ApiCallError as e:
        raise ApiError(502, str(e)) from None
    except OSError as e:
        raise ApiError(500, f"Dateifehler: {e.strerror or e}") from None


def prompt_settings(home, runner=None) -> dict:
    from . import keychain, prompt
    s = prompt.load_settings(home)
    s["key"] = keychain.has_key(runner or keychain.run)
    s["default_model"] = prompt.DEFAULT_MODEL
    return s


def prompt_settings_save(home, body, runner=None) -> dict:
    from . import prompt
    _prompt_call(prompt.save_settings, home, body)
    return prompt_settings(home, runner)


def _project_rel(v: config.VaultConfig, title: str) -> str:
    from .vaultwrite import safe_stem
    return f"{v.project_dir}/{safe_stem(title)}"


# Welcher Projektordner zu welcher Planung gehört (beim Anlegen gemerkt, in den App-Daten, nie im Tresor)
def _projects_file(home, vault_id: str) -> Path:
    return Path(home) / "vaults" / vault_id / "projects.json"


def _remember_project(home, vault_id: str, plan_id: str, folder: str):
    f = _projects_file(home, vault_id)
    data = _load_json(f)
    data = data if isinstance(data, dict) else {}
    data[plan_id] = folder
    f.parent.mkdir(parents=True, exist_ok=True)
    tmp = f.with_suffix(".tmp")
    tmp.write_text(json.dumps(data, ensure_ascii=False, indent=1, sort_keys=True), encoding="utf-8")
    os.replace(tmp, f)


def _plan_project(home, v: config.VaultConfig, plan_id: str, title: str) -> str:
    """Projektordner der Planung: der beim Anlegen gemerkte, solange es ihn gibt; sonst der Name aus dem Titel."""
    from . import vaultwrite as vw
    data = _load_json(_projects_file(home, v.id))
    rel = data.get(plan_id) if isinstance(data, dict) else None
    if isinstance(rel, str):
        try:
            vw.check_rel(rel)
            p = Path(v.path) / rel
            if p.is_dir() and not p.is_symlink():
                return rel
        except ValueError:
            pass
    return _project_rel(v, title)


def plan_prompt(home, vault_id: str, plan_id: str, body) -> dict:
    from . import plans, prompt
    v = _vault(home, vault_id)
    root = Path(v.path)
    plan = _plan_call(plans.load_plan, root, v, plan_id)
    settings = prompt.load_settings(home)
    pid = body.get("profile") if isinstance(body, dict) else None
    profile = _prompt_call(prompt.find_profile, settings, pid)
    project = _plan_project(home, v, plan_id, plan["title"])
    sources = prompt.read_sources(root, profile["sources"], project)
    plan_dir = root / v.plan_dir
    text = prompt.build_prompt(plan["blocks"], profile, sources, plan["title"],
                               image_path=lambda src: str(plan_dir / src))
    proj_path = root / project
    return {"prompt": text, "chars": len(text), "profile": profile["id"],
            "sources": [{k: s[k] for k in ("path", "found", "cut")} for s in sources],
            "project": project, "project_exists": proj_path.is_dir() and not proj_path.is_symlink(),
            "vault_path": str(root)}


def _backup_before(home, v, root: Path, folder_rel: str, reason: str):
    """Sicherung vor Claude Code (Übergabe, Hintergrund-Lauf, Antwort), wenn im Tresor eingeschaltet."""
    if not v.backup:
        return None

    def before():
        from . import backup
        b = _backup_call(backup.create, home, v.id, root, folder_rel, reason, _clock(), exclude=config.effective_exclude(v),
                         limits=backup.LIMITS, keep=v.backup_keep, skip_files=[v.catalog_path or ""])
        return {"backup": b["id"]}
    return before


def plan_handoff(home, vault_id: str, plan_id: str, body, runner=None, clock=None) -> dict:
    """Body: {"prompt", "target": vault|project, "mode"?: terminal|background, "level"?, "skip_backup"?}."""
    from . import keychain, plans, prompt, settings
    v = _vault(home, vault_id)
    root = Path(v.path)
    if not isinstance(body, dict):
        raise ApiError(400, "Ungültige Anfrage.")
    stored = settings.load(home)
    mode = body.get("mode", stored["handoff_mode"])
    level = body.get("level", stored["handoff_level"])
    if mode not in settings.MODES or level not in settings.LEVELS:
        raise ApiError(400, "Unbekannte Art der Übergabe oder Rechte-Stufe.")
    folder, folder_rel = root, ""
    plan = _plan_call(plans.load_plan, root, v, plan_id)
    if body.get("target") == "project":
        folder_rel = _plan_project(home, v, plan_id, plan["title"])
        p = root / folder_rel
        if not p.is_dir() or p.is_symlink():
            raise ApiError(404, "Den Projektordner gibt es noch nicht.")
        folder = p
    if mode != stored["handoff_mode"] or level != stored["handoff_level"]:
        try:
            settings.save(home, {"handoff_mode": mode, "handoff_level": level}, trusted=True)
        except OSError:
            pass
    before = None if body.get("skip_backup") else _backup_before(home, v, root, folder_rel,
                                                                 f"vor Übergabe: {plan['title']}")
    if mode == "background":
        res = _start_run(home, v, folder, folder_rel, plan["title"], body.get("prompt"), level, before,
                         clock or _clock(), runner)
        res["mode"] = "background"
        return res

    def default_runner(args):
        code, _ = keychain.run(args)
        if code != 0:
            raise prompt.HandoffError("Das Terminal konnte nicht geöffnet werden.")
    from . import backup
    try:
        res = _prompt_call(prompt.handoff, home, folder, body.get("prompt"), runner or default_runner, before)
    except backup.BackupTooLarge as e:
        return {"ask": "too_large", "size": e.size, "count": e.count}
    res["mode"] = "terminal"
    return res


# --- Hintergrund-Läufe -------------------------------------------------------------------
def _run_call(fn, *args, **kw):
    from . import runs
    try:
        return fn(*args, **kw)
    except runs.RunBusy as e:
        raise ApiError(409, str(e)) from None
    except runs.RunError as e:
        raise ApiError(409, str(e)) from None
    except LookupError as e:
        raise ApiError(404, str(e)) from None
    except FileNotFoundError as e:
        raise ApiError(404, str(e) or "Nicht gefunden.") from None
    except ValueError as e:
        raise ApiError(400, str(e)) from None
    except OSError as e:
        raise ApiError(500, f"Dateifehler: {e.strerror or e}") from None


def _start_run(home, v, folder: Path, folder_rel: str, title: str, text, level: str, before, clock,
               runner=None, resume=None, meta=None) -> dict:
    from . import backup, prompt, runs
    if not isinstance(text, str) or not text.strip() or len(text) > prompt.PROMPT_MAX + 100:
        raise ApiError(400, "Der Auftrag ist leer oder zu lang.")
    path = claude_path(home, runner)
    if not path:
        raise ApiError(409, "Claude Code wurde auf diesem Mac nicht gefunden (Einstellungen → Claude Code).")
    if runs.active() is not None:  # vor der Sicherung prüfen; start() prüft noch einmal sicher
        raise ApiError(409, "Claude arbeitet gerade an einem anderen Auftrag. Bitte warten oder den Lauf abbrechen.")
    try:
        return _run_call(runs.start, home, v.id, folder, folder_rel, title, text, level, clock, path,
                         before=before, resume=resume, meta=meta)
    except backup.BackupTooLarge as e:
        return {"ask": "too_large", "size": e.size, "count": e.count}


def _run_data(home, run_id: str) -> dict:
    from . import runs
    run = _run_call(runs.get, home, run_id)
    return run.summary() if isinstance(run, runs.Run) else dict(run or {})


def _run_folder(home, data: dict):
    """Tresor und Ordner eines Laufs neu bestimmen (nie dem gespeicherten absoluten Pfad vertrauen)."""
    from . import vaultwrite as vw
    v = _vault(home, str(data.get("vault") or ""))
    root = Path(v.path)
    rel = data.get("folder_rel") or ""
    if rel:
        try:
            vw.check_folder(rel)
        except ValueError:
            raise ApiError(404, "Den Ordner des Laufs gibt es nicht mehr.") from None
    folder = root / rel if rel else root
    if not folder.is_dir() or (rel and folder.is_symlink()):
        raise ApiError(404, "Den Ordner des Laufs gibt es nicht mehr.")
    return v, root, rel, folder


def _resumable(data: dict) -> str:
    if data.get("status") == "running":
        raise ApiError(409, "Der Lauf ist noch nicht fertig.")
    session = data.get("session") or ""
    if not session:
        raise ApiError(409, "Dieser Lauf lässt sich nicht fortsetzen (keine Sitzung).")
    return session


def runs_list(home) -> dict:
    from . import runs
    return {"runs": runs.list_runs(home)}


def runs_active(home) -> dict:
    """Laufender Lauf (für Seitenleiste und Hülle) und ob die Hülle bei Ende eine Mitteilung zeigen soll."""
    from . import runs, settings
    run = runs.active()
    out = {"run": None, "notify": settings.load(home)["notify"]}
    if run is not None:
        s = run.summary()
        s.pop("result", None)
        out["run"] = s
    return out


def run_status(home, run_id: str, since) -> dict:
    from . import runs
    try:
        since = max(0, int(since or 0))
    except (TypeError, ValueError):
        since = 0
    return _run_call(runs.status, home, run_id, since)


def run_cancel(home, run_id: str) -> dict:
    from . import runs
    _run_data(home, run_id)
    return {"ok": runs.cancel(run_id)}


def run_reply(home, run_id: str, body, runner=None, clock=None) -> dict:
    """Antwort auf einen fertigen Lauf: gleiche Sitzung (--resume), gleiche Rechte, neue Sicherung (V16)."""
    data = _run_data(home, run_id)
    text = body.get("text") if isinstance(body, dict) else None
    if not isinstance(text, str) or not text.strip():
        raise ApiError(400, "Die Antwort ist leer.")
    session = _resumable(data)
    v, root, rel, folder = _run_folder(home, data)
    title = str(data.get("title") or "Auftrag")
    before = _backup_before(home, v, root, rel, f"vor Antwort: {title}")
    return _start_run(home, v, folder, rel, title, text, data.get("level"), before, clock or _clock(), runner,
                      resume=session)


def run_terminal(home, run_id: str, runner=None) -> dict:
    """Setzt die Sitzung eines fertigen Laufs im Terminal fort (K7)."""
    from . import keychain, prompt
    data = _run_data(home, run_id)
    session = _resumable(data)
    _, _, _, folder = _run_folder(home, data)

    def default_runner(args):
        code, _ = keychain.run(args)
        if code != 0:
            raise prompt.HandoffError("Das Terminal konnte nicht geöffnet werden.")
    return _prompt_call(prompt.resume_handoff, home, folder, session, runner or default_runner)


def claude_key_set(home, body, runner=None) -> dict:
    from . import keychain
    key = body.get("key") if isinstance(body, dict) else None
    _prompt_call(keychain.set_key, key, runner or keychain.run)
    return {"key": keychain.has_key(runner or keychain.run)}


def claude_key_delete(home, runner=None) -> dict:
    from . import keychain
    keychain.delete_key(runner or keychain.run)
    return {"key": keychain.has_key(runner or keychain.run)}


def claude_sharpen(home, body, runner=None, urlopen=None) -> dict:
    import urllib.request
    from . import claude_api, keychain, prompt
    text = body.get("prompt") if isinstance(body, dict) else None
    if not isinstance(text, str) or not text.strip() or len(text) > prompt.PROMPT_MAX + 100:
        raise ApiError(400, "Der Prompt ist leer oder zu lang.")
    key = _prompt_call(keychain.get_key, runner or keychain.run)
    model = prompt.load_settings(home)["model"]
    out = _prompt_call(claude_api.sharpen, key, model, text, urlopen or urllib.request.urlopen)
    return {"text": out, "model": model}


# --- Projektordner aus einer Planung ----------------------------------------------------
def _project_args(body):
    if not isinstance(body, dict):
        raise ApiError(400, "Ungültige Anfrage.")
    name = body.get("name")
    if name is not None and not isinstance(name, str):
        raise ApiError(400, "Ungültiger Name.")
    return name, body.get("skills") or []


def project_preview(home, vault_id: str, plan_id: str, body, now=None) -> dict:
    from datetime import datetime
    from . import project
    v = _vault(home, vault_id)
    name, skills = _project_args(body)
    return _plan_call(project.preview, Path(v.path), v, plan_id, name, skills, now or datetime.now())


def project_create(home, vault_id: str, plan_id: str, body, now=None) -> dict:
    from datetime import datetime
    from . import project
    v = _vault(home, vault_id)
    name, skills = _project_args(body)
    try:
        res = _plan_call(project.create, Path(v.path), v, plan_id, name, skills, now or datetime.now())
        _remember_project(home, vault_id, plan_id, res["folder"])
        return res
    except ApiError as e:
        if e.status == 400 and "gibt es schon" in e.message:
            raise ApiError(409, e.message) from None
        raise


# --- Neues Wissensgebiet (0.10.1) --------------------------------------------------------
def areas_list(home, vault_id: str) -> dict:
    from . import area
    v = _vault(home, vault_id)
    return {"areas": area.find(v), "kinds": list(area.KINDS), "folders": area.folders(v), "root": v.path,
            "care_exclude": list(v.care_exclude)}


def area_preview(home, vault_id: str, body, today=None) -> dict:
    from . import area
    return _setup_call(area.preview, _vault(home, vault_id), body, today)


def area_apply(home, vault_id: str, body, today=None) -> dict:
    from . import area
    res = _setup_call(area.apply, home, _vault(home, vault_id), body, today)
    reindex(home, vault_id, force=True)
    return res


# --- Einrichtungs-Assistent -------------------------------------------------------------
def _setup_args(body):
    if not isinstance(body, dict):
        raise ApiError(400, "Ungültige Anfrage.")
    return (body.get("mode"), body.get("path"), body.get("name"), body.get("template"), body.get("claude_md"))


def _setup_call(fn, *args):
    try:
        return fn(*args)
    except FileExistsError as e:
        raise ApiError(409, str(e)) from None
    except FileNotFoundError as e:
        raise ApiError(404, str(e)) from None
    except ValueError as e:
        raise ApiError(400, str(e)) from None
    except OSError as e:
        raise ApiError(500, f"Dateifehler: {e.strerror or e}") from None


def setup_templates() -> dict:
    from . import setup
    return {"templates": setup.list_templates()}


def setup_preview(home, body) -> dict:
    from . import setup
    return _setup_call(setup.preview, home, *_setup_args(body))


def setup_apply(home, body) -> dict:
    from . import setup
    res = _setup_call(setup.apply, home, *_setup_args(body))
    reindex(home, res["vault_id"], force=True)
    out = _vault_dict(home, _vault(home, res["vault_id"]))
    out.update({"created": res["created"], "kept": res["kept"]})
    return out


# --- Sicherungen --------------------------------------------------------------------------
def _clock():
    from datetime import datetime
    return datetime.now


def _backup_call(fn, *args, **kw):
    from . import backup, vaultwrite
    try:
        return fn(*args, **kw)
    except backup.BackupTooLarge:
        raise
    except KeyError as e:
        raise ApiError(404, e.args[0] if e.args else "Nicht gefunden.") from None
    except FileNotFoundError as e:
        raise ApiError(404, str(e) or "Nicht gefunden.") from None
    except vaultwrite.WriteConflict as e:
        raise ApiError(409, str(e)) from None
    except ValueError as e:
        raise ApiError(400, str(e)) from None
    except OSError as e:
        raise ApiError(500, f"Dateifehler: {e.strerror or e}") from None


def backups_view(home, vault_id: str) -> dict:
    from . import backup
    v = _vault(home, vault_id)
    return {"enabled": v.backup, "keep": v.backup_keep, "dir": str(backup.base_dir(home, v.id)),
            "backups": _backup_call(backup.list_backups, home, v.id)}


def backup_view(home, vault_id: str, backup_id: str) -> dict:
    from . import backup
    v = _vault(home, vault_id)
    return _backup_call(backup.compare, home, v.id, backup_id, Path(v.path), exclude=config.effective_exclude(v),
                        skip_files=[v.catalog_path or ""])


def backup_diff(home, vault_id: str, backup_id: str, rel: str) -> dict:
    from . import backup
    v = _vault(home, vault_id)
    return _backup_call(backup.diff, home, v.id, backup_id, Path(v.path), rel or "")


def backup_now(home, vault_id: str, body, clock=None) -> dict:
    """Knopf „Jetzt sichern“: ganzer Tresor. Zu groß → {"ask": "too_large"}, mit force trotzdem."""
    from . import backup
    v = _vault(home, vault_id)
    force = isinstance(body, dict) and body.get("force") is True
    limits = (float("inf"), float("inf")) if force else backup.LIMITS
    try:
        return _backup_call(backup.create, home, v.id, Path(v.path), "", "von Hand", clock or _clock(),
                            exclude=config.effective_exclude(v), limits=limits, keep=v.backup_keep,
                            skip_files=[v.catalog_path or ""])
    except backup.BackupTooLarge as e:
        return {"ask": "too_large", "size": e.size, "count": e.count}


def backup_restore(home, vault_id: str, backup_id: str, body, clock=None) -> dict:
    """Body: {"files": {Pfad: Fingerabdruck beim Anzeigen oder null, wenn die Datei fehlte}}."""
    from . import backup
    v = _vault(home, vault_id)
    files = body.get("files") if isinstance(body, dict) else None
    if not isinstance(files, dict) or not files:
        raise ApiError(400, "Bitte Dateien zum Zurückholen wählen.")
    if not all(isinstance(k, str) and (x is None or isinstance(x, str)) for k, x in files.items()):
        raise ApiError(400, "Ungültige Anfrage.")
    return _backup_call(backup.restore, home, v.id, backup_id, Path(v.path), files, clock or _clock())


def backups_folder(home, vault_id: str) -> Path:
    from . import backup
    v = _vault(home, vault_id)
    d = backup.base_dir(home, v.id)
    d.mkdir(parents=True, exist_ok=True)
    os.chmod(d, 0o700)
    return d


# --- Wiedervorlage ------------------------------------------------------------------------
def review_view(home, vault_id: str, today=None) -> dict:
    from datetime import date
    from . import review
    _vault(home, vault_id)
    db = _require_index(home, vault_id)
    return review.due(db, today or date.today())


def review_set(home, vault_id: str, note_id: str, body, clock=None) -> dict:
    """Body: {"when": morgen|woche|monat|entfernen|JJJJ-MM-TT, "fp": Fingerabdruck beim Anzeigen}."""
    from . import review
    v = _vault(home, vault_id)
    if not isinstance(body, dict) or not isinstance(body.get("fp"), str) or "when" not in body:
        raise ApiError(400, "Ungültige Anfrage.")
    _, meta, _ = _read_note(home, vault_id, note_id)
    res = _backup_call(review.set_review, home, v.id, Path(v.path), meta["path"], v.review_field, body["when"],
                       body["fp"], clock or _clock())
    if res is None:
        raise ApiError(500, "Unbekannter Fehler.")
    return res


# --- Hinweis auf neue Versionen --------------------------------------------------------------
def update_view(home, fetch=None, clock=None) -> dict:
    from . import __version__, update
    return update.check(home, __version__, fetch or update.default_fetch(__version__), clock or time.time)


def update_settings(home, body, fetch=None, clock=None) -> dict:
    from . import update
    try:
        update.settings(home, body)
    except ValueError as e:
        raise ApiError(400, str(e)) from None
    return update_view(home, fetch, clock)


# --- Tagesnotiz ---------------------------------------------------------------------------
DAILY_TEMPLATE = "Tagesnotiz.md"


def daily_note(home, vault_id: str, now=None) -> dict:
    """Legt die Tagesnotiz JJJJ-MM-TT.md an (oder findet sie). Vorlage „Tagesnotiz.md“ mit {{datum}}."""
    from datetime import datetime
    from . import vaultwrite as vw
    v = _vault(home, vault_id)
    root = Path(v.path)
    day = (now or datetime.now()).date().isoformat()
    folder = v.daily_dir or v.inbox_dir
    rel = f"{folder}/{day}.md" if folder else f"{day}.md"
    note_id = rel[:-3]
    try:
        p = vw.target(root, rel)
        if p.is_file() and not p.is_symlink():
            return {"id": note_id, "created": False}
        text = f"# {day}\n\n"
        tpl = root / v.template_dir / DAILY_TEMPLATE
        if v.template_dir and tpl.is_file() and not tpl.is_symlink() and not _has_symlink(root, tpl):
            try:
                text = tpl.read_text(encoding="utf-8").replace("{{datum}}", day)
            except (OSError, UnicodeDecodeError):
                pass
        try:
            vw.create_file(root, rel, text.encode("utf-8"))
            created = True
        except FileExistsError:
            created = False
    except ValueError as e:
        raise ApiError(400, str(e)) from None
    except OSError as e:
        raise ApiError(500, f"Dateifehler: {e.strerror or e}") from None
    reindex(home, vault_id, force=True)
    return {"id": note_id, "created": created}


# --- Aufgaben, Verweis-Vorschau, Zuletzt geändert ------------------------------------------
def tasks_view(home, vault_id: str, done: bool = False) -> dict:
    """Offene Aufgaben je Notiz, mit done=True die erledigten (K1: „Erledigte zeigen“)."""
    from .store import open_tasks
    v = _vault(home, vault_id)
    db = _require_index(home, vault_id)
    groups: dict = {}
    for nid, title, line, text in open_tasks(db, done=done):
        g = groups.setdefault(nid, {"id": nid, "title": title, "folder": posixpath.dirname(nid), "tasks": []})
        g["tasks"].append({"line": line, "text": text})
    for g in groups.values():  # Fingerabdruck zum Abhaken
        meta = note_meta(db, g["id"])
        g["fp"] = _note_fp(v, meta["path"]) if meta else ""
    out = sorted(groups.values(), key=lambda g: (sort_key(g["id"]), g["id"]))
    return {"groups": out, "count": sum(len(g["tasks"]) for g in out), "done": done}


def task_done(home, vault_id: str, body, clock=None) -> dict:
    """Body: {"id": Notiz, "line": Zeile ab 1, "text": Aufgabentext, "fp": Fingerabdruck}. Vorher Einzelsicherung."""
    return _task_set(home, vault_id, body, clock, True)


def task_open(home, vault_id: str, body, clock=None) -> dict:
    """K1: erledigte Aufgabe wieder öffnen („[x]“ → „[ ]“). Gleicher Body, vorher Einzelsicherung."""
    return _task_set(home, vault_id, body, clock, False)


def _task_set(home, vault_id: str, body, clock, done: bool) -> dict:
    from . import backup, vaultwrite
    if (not isinstance(body, dict) or not isinstance(body.get("id"), str) or not isinstance(body.get("text"), str)
            or not isinstance(body.get("fp"), str) or isinstance(body.get("line"), bool)
            or not isinstance(body.get("line"), int)):
        raise ApiError(400, "Ungültige Anfrage.")
    v = _vault(home, vault_id)
    root = Path(v.path)
    _, meta, _ = _read_note(home, vault_id, body["id"])
    p = _disk_path(root, meta["path"])
    if p is None or _note_fp(v, meta["path"]) != body["fp"]:
        raise ApiError(409, "Die Datei wurde inzwischen geändert.")
    from .note import done_tasks, open_tasks
    try:
        body_text = p.read_bytes().decode("utf-8", errors="replace").lstrip("\ufeff")
    except OSError as e:
        raise ApiError(500, f"Dateifehler: {e.strerror or e}") from None
    if (body["line"], " ".join(body["text"].split())) not in (open_tasks(body_text) if done else done_tasks(body_text)):
        raise ApiError(409, "Die Aufgabe steht nicht mehr in dieser Zeile.")  # vor der Sicherung prüfen
    reason = "vor Aufgabe erledigt" if done else "vor Aufgabe wieder öffnen"
    b = _backup_call(backup.create_single, home, v.id, root, meta["path"], reason, clock or _clock())
    fn = vaultwrite.set_task_done if done else vaultwrite.set_task_open
    fp = _backup_call(fn, root, meta["path"], body["line"], body["text"], body["fp"])
    reindex(home, vault_id, force=True)
    return {"fp": fp, "line": body["line"], "backup": b["id"], "path": meta["path"]}


# --- Stufe 8a: Löschliste (Papierkorb über die Hülle) -------------------------------------------
TRASH_RUNNER = "auto"  # für Tests ersetzbar; "auto" = Hülle aus THEBRAIN_TRASH_HELPER, None = keine Hülle


def _trash_runner():
    from . import trash
    return trash.helper_runner() if TRASH_RUNNER == "auto" else TRASH_RUNNER


def _trash_ids(body) -> list:
    ids = body.get("ids") if isinstance(body, dict) else None
    if not isinstance(ids, list) or not all(isinstance(i, str) for i in ids) or len(ids) > 500:
        raise ApiError(400, "Ungültige Anfrage.")
    return [_nfc(i) for i in ids]


def trash_preview(home, vault_id: str, body) -> dict:
    """Spalten der Löschliste und Anhänge, die nur in diesen Notizen vorkommen. Ändert nichts."""
    from . import trash
    _vault(home, vault_id)
    _require_index(home, vault_id)
    res = trash.candidates(home, vault_id, _trash_ids(body))
    res["available"] = _trash_runner() is not None
    return res


def trash_remove(home, vault_id: str, body, clock=None, now=None) -> dict:
    """Body: {"ids": [...], "with_attachments": bool, "expected": {Pfad: Fingerabdruck}} aus der bestätigten
    Vorschau. Vorher Sicherung, dann Papierkorb über die Hülle, danach neu einlesen."""
    from . import backup, trash
    ids = _trash_ids(body)
    if not isinstance(body.get("with_attachments", False), bool) or not isinstance(body.get("expected", {}), dict) \
            or not isinstance(body.get("dismiss_comments", False), bool):
        raise ApiError(400, "Ungültige Anfrage.")
    _vault(home, vault_id)
    _require_index(home, vault_id)
    try:
        res = trash.remove(home, vault_id, ids, body.get("with_attachments", False), body.get("expected", {}),
                           _trash_runner(), clock or _clock(), now or time.monotonic,
                           dismiss_comments=body.get("dismiss_comments", False))
    except trash.TrashError as e:
        raise ApiError(409, str(e)) from None
    except backup.BackupTooLarge:
        raise ApiError(409, "Sicherung zu groß, nichts gelöscht.") from None
    except (OSError, ValueError) as e:
        raise ApiError(500, f"Sicherung fehlgeschlagen, nichts gelöscht: {e}") from None
    if res["deleted"]:
        try:  # gelöscht ist schon: ein Fehler beim Einlesen darf das Ergebnis (Zurücknehmen) nicht verschlucken
            reindex(home, vault_id, force=True)
        except Exception as e:  # noqa: BLE001
            res["warning"] = (res.get("warning") or f"Gelöscht, neu einlesen misslang: {e}")[:300]
    return res


def trash_undo(home, vault_id: str, body, now=None) -> dict:
    """Body: {"token": …}. Legt die gelöschten Dateien aus der Sicherung wieder an (nur, wenn der Pfad frei ist)."""
    from . import trash
    if not isinstance(body, dict) or not isinstance(body.get("token"), str):
        raise ApiError(400, "Ungültige Anfrage.")
    _vault(home, vault_id)
    try:
        res = trash.undo(home, vault_id, body["token"], now or time.monotonic)
    except trash.TrashError as e:
        raise ApiError(410, str(e)) from None
    if res["restored"]:
        reindex(home, vault_id, force=True)
    return res


# --- Stufe 8a: Einrichtungs-Prompt für Claude Code ----------------------------------------------
def setup_prompt_preview(home, vault_id: str, body) -> dict:
    """Body: {"mode": first|followup, "intent"?: Text}. Sammelt lokal ohne KI, enthält keine Notiztexte."""
    from . import setup_prompt
    if not isinstance(body, dict) or body.get("mode") not in setup_prompt.MODES \
            or not isinstance(body.get("intent", ""), str):
        raise ApiError(400, "Ungültige Anfrage.")
    v = _vault(home, vault_id)
    root = Path(v.path)
    if not root.is_dir():
        raise ApiError(404, "Tresor-Ordner nicht gefunden.")
    c = setup_prompt.collect(root, v, _db(home, vault_id), body["mode"], _graph(home, vault_id))
    res = setup_prompt.build(c, body["mode"], body.get("intent", ""))
    res["has_last"] = bool(setup_prompt.load_last(home, vault_id))
    return res


def setup_prompt_last(home, vault_id: str) -> dict:
    from . import setup_prompt
    _vault(home, vault_id)
    return setup_prompt.load_last(home, vault_id)


def setup_prompt_remember(home, vault_id: str, body) -> dict:
    """Merkt den (evtl. bearbeiteten) Prompt in den App-Daten, nie im Tresor (K7)."""
    from . import setup_prompt
    if not isinstance(body, dict):
        raise ApiError(400, "Ungültige Anfrage.")
    _vault(home, vault_id)
    try:
        setup_prompt.save_last(home, vault_id, body.get("prompt"), body.get("mode"))
    except ValueError as e:
        raise ApiError(400, str(e)) from None
    return {"ok": True}


def setup_prompt_handoff(home, vault_id: str, body, runner=None) -> dict:
    """Body: {"prompt", "mode", "skip_backup"?}. Öffnet Claude Code im Terminal im Tresor-Ordner (wie die Übergabe
    aus der Vorplanung). Vorher Sicherung, wenn im Tresor eingeschaltet. Claude legt erst nach deinem Ja etwas an."""
    from . import backup, keychain, prompt
    setup_prompt_remember(home, vault_id, body)
    v = _vault(home, vault_id)
    root = Path(v.path)
    before = None if body.get("skip_backup") else _backup_before(home, v, root, "", "vor Einrichtungs-Prompt")

    def default_runner(args):
        code, _ = keychain.run(args)
        if code != 0:
            raise prompt.HandoffError("Das Terminal konnte nicht geöffnet werden.")
    try:
        res = _prompt_call(prompt.handoff, home, root, body.get("prompt"), runner or default_runner, before)
    except backup.BackupTooLarge as e:
        return {"ask": "too_large", "size": e.size, "count": e.count}
    res["mode"] = "terminal"
    return res


# --- K7: passende Zielnotiz für eine Notiz im Posteingang (ohne KI) ------------------------------
SUGGEST_MAX = 3
SUGGEST_TEXT_MAX = 10_000


def suggest_target(home, vault_id: str, note_id: str) -> dict:
    """Bis zu 3 Notizen außerhalb des Posteingangs mit den meisten gemeinsamen seltenen Wörtern, dazu der Text der
    Notiz ohne Kopf (höchstens 10.000 Zeichen) zum Vorausfüllen des Eintrags."""
    from . import check
    v = _vault(home, vault_id)
    db, meta, note = _read_note(home, vault_id, note_id)
    inbox = v.inbox_dir.rstrip("/") + "/"
    text = (note.body or "").strip()
    out = {"inbox": meta["path"].startswith(inbox), "text": text[:SUGGEST_TEXT_MAX],
           "cut": len(text) > SUGGEST_TEXT_MAX, "notes": []}
    if not out["inbox"]:
        return out
    words = check.rarest_words(db, (note.title or "") + " " + text[:SUGGEST_TEXT_MAX])
    for nid, title in check.similar_notes(db, words, 30):
        if nid == note.id or (nid + "/").startswith(inbox) or nid.startswith(inbox):
            continue
        out["notes"].append({"id": nid, "title": title, "folder": posixpath.dirname(nid)})
        if len(out["notes"]) >= SUGGEST_MAX:
            break
    return out


PEEK_CHARS = 300
_PEEK_RULES = [
    (re.compile(r"```.*?```", re.S), " "),
    (re.compile(r"!\[\[[^\]]*\]\]"), ""),
    (re.compile(r"!\[[^\]]*\]\([^)]*\)"), ""),
    (re.compile(r"\[\[([^\]|]*)\|([^\]]*)\]\]"), r"\2"),
    (re.compile(r"\[\[([^\]]*)\]\]"), r"\1"),
    (re.compile(r"\[([^\]]*)\]\([^)]*\)"), r"\1"),
    (re.compile(r"^\s{0,3}#{1,6}\s+.*$", re.M), " "),
    (re.compile(r"^\s*(?:[-*+]|\d+[.)])\s+(?:\[[ xX]\]\s+)?", re.M), ""),
    (re.compile(r"^\s*>\s?", re.M), ""),
    (re.compile(r"[*_`~]+"), ""),
    (re.compile(r"<[^>]+>"), ""),
]


def peek_text(body: str, limit: int = PEEK_CHARS) -> str:
    """Anfang einer Notiz als schlichter Text (ohne Kopf, Überschriften und Markdown-Zeichen)."""
    t = body
    for rx, rep in _PEEK_RULES:
        t = rx.sub(rep, t)
    t = " ".join(t.split())
    if len(t) > limit:
        t = t[:limit].rsplit(" ", 1)[0].rstrip(" ,.;:") + "…"
    return t


def peek_view(home, vault_id: str, note_id: str) -> dict:
    _, _, note = _read_note(home, vault_id, note_id)
    return {"id": note.id, "title": note.title, "text": peek_text(note.body)}


RECENT_DAYS = (1, 7, 30)


def recent_view(home, vault_id: str, days, now=None) -> dict:
    from .store import recent_notes
    _vault(home, vault_id)
    db = _require_index(home, vault_id)
    try:
        d = int(days)
    except (TypeError, ValueError):
        d = 7
    if d not in RECENT_DAYS:
        d = 7
    t = time.time() if now is None else now
    rows = recent_notes(db, t - d * 86_400)
    return {"days": d, "notes": [{"id": r[0], "title": r[1], "mtime": r[2], "folder": posixpath.dirname(r[0])}
                                 for r in rows]}


# --- Claude Code (Einstellungen) -------------------------------------------------------------
def claude_path(home, runner=None, remember: bool = True):
    """Gefundener Pfad zu Claude Code (V1) oder None. Ein neuer Fund wird gemerkt."""
    from . import claude_code, settings
    s = settings.load(home)
    found = claude_code.find_claude(s, runner=runner or claude_code.default_runner)
    if found and remember and not s["claude_path"] and found != s["claude_found"]:
        try:
            settings.save(home, {"claude_found": found}, trusted=True)
        except OSError:
            pass
    return found


def claude_code_view(home, runner=None, check: bool = False) -> dict:
    """Einstellungen → Claude Code: Pfad, Version (nur bei „Prüfen“), KI für Einträge, Übergabe."""
    from . import claude_code, keychain, settings
    s = settings.load(home)
    path = claude_path(home, runner)
    out = {k: s[k] for k in ("claude_path", "entry_engine", "handoff_mode", "handoff_level", "run_minutes", "notify",
                             "entry_time")}
    out.update({"found": path or "", "version": "", "key": keychain.has_key(keychain.run if runner is None else runner)})
    if path and check:
        out["version"] = claude_code.version(path, runner or claude_code.default_runner)
    return out


def claude_code_save(home, body, runner=None) -> dict:
    from . import settings
    try:
        settings.save(home, body)
    except ValueError as e:
        raise ApiError(400, str(e)) from None
    return claude_code_view(home, runner)


# --- Paperless (nur lesen) -------------------------------------------------------------------
_pl_state = {"state": "", "time": 0.0, "detail": ""}   # letzter bekannter Stand für die Anbindungen
_pl_lock = threading.Lock()


def _pl_mark(state: str, detail: str = "") -> None:
    import time as _t
    with _pl_lock:
        _pl_state.update(state=state, time=_t.monotonic(), detail=detail[:200])


def _paperless_call(fn, *args, **kw):
    from . import keychain, paperless
    try:
        out = fn(*args, **kw)
    except paperless.Denied as e:
        _pl_mark("denied", str(e))
        raise ApiError(409, str(e)) from None
    except paperless.NotFound as e:
        raise ApiError(404, str(e)) from None
    except paperless.TooLarge as e:
        raise ApiError(413, str(e)) from None
    except paperless.Unreachable as e:
        _pl_mark("unreachable", str(e))
        raise ApiError(502, str(e)) from None
    except paperless.PaperlessError as e:
        raise ApiError(502, str(e)) from None
    except keychain.KeychainError as e:
        raise ApiError(409, str(e)) from None
    except ValueError as e:
        raise ApiError(400, str(e)) from None
    _pl_mark("ok")
    return out


def paperless_client(home, runner=None, fetch=None):
    """Client mit Token aus dem Schlüsselbund. Aus oder unvollständig → 409."""
    from . import keychain, paperless
    s = paperless.load_settings(home)
    if not s["enabled"] or not s["url"]:
        raise ApiError(409, "Paperless ist nicht eingeschaltet (Einstellungen → Paperless).")
    try:
        token = keychain.get_key(runner or keychain.run, service="paperless")
    except keychain.KeychainError as e:
        raise ApiError(409, str(e)) from None
    return paperless.Client(s["url"], token, fetch)


def paperless_settings(home, runner=None) -> dict:
    from . import keychain, paperless
    s = paperless.load_settings(home)
    s["token"] = keychain.has_key(runner or keychain.run, service="paperless")
    s["http"] = s["url"].startswith("http://")
    return s


def paperless_settings_save(home, body, runner=None, resolve=None) -> dict:
    from . import paperless
    try:
        if resolve is None:
            paperless.save_settings(home, body)
        else:
            paperless.save_settings(home, body, resolve)
    except ValueError as e:
        raise ApiError(400, str(e)) from None
    except OSError as e:
        raise ApiError(500, f"Dateifehler: {e.strerror or e}") from None
    paperless.clear_cache()
    _pl_mark("")
    return paperless_settings(home, runner)


def paperless_token_set(home, body, runner=None) -> dict:
    from . import keychain
    token = body.get("token") if isinstance(body, dict) else None
    try:
        keychain.set_key(token, runner or keychain.run, service="paperless")
    except ValueError as e:
        raise ApiError(400, str(e)) from None
    except keychain.KeychainError as e:
        raise ApiError(409, str(e)) from None
    _pl_mark("")
    return paperless_settings(home, runner)


def paperless_token_delete(home, runner=None) -> dict:
    from . import keychain
    keychain.delete_key(runner or keychain.run, service="paperless")
    _pl_mark("")
    return paperless_settings(home, runner)


def paperless_check(home, runner=None, fetch=None) -> dict:
    """„Verbindung prüfen“: Version und Zahl der Dokumente."""
    c = paperless_client(home, runner, fetch)
    info = _paperless_call(c.info)
    return {"ok": True, "version": info["version"], "api_version": info["api_version"], "count": info["count"]}


SEARCH_MIN = 3


def _page(value, default=1) -> int:
    try:
        return max(1, min(1000, int(value)))
    except (TypeError, ValueError):
        return default


def paperless_search(home, q, page=1, limit=None, runner=None, fetch=None) -> dict:
    """Suche in Paperless (V23, V24). Unter 3 Zeichen ohne Anfrage."""
    q = " ".join(str(q or "").split())[:200]
    if len(q) < SEARCH_MIN:
        return {"count": 0, "results": [], "more": False, "short": True}
    c = paperless_client(home, runner, fetch)
    size = 5 if str(limit) == "5" else 25
    return _paperless_call(c.search, q, _page(page), size)


def paperless_inbox(home, page=1, runner=None, fetch=None) -> dict:
    c = paperless_client(home, runner, fetch)
    return _paperless_call(c.inbox, _page(page))


def paperless_inbox_count(home, runner=None, fetch=None) -> dict:
    """Zahl im Paperless-Posteingang (K3). Aus → ohne Anfrage."""
    from . import paperless
    if not paperless.load_settings(home)["enabled"]:
        return {"enabled": False, "count": 0}
    c = paperless_client(home, runner, fetch)
    return {"enabled": True, "count": _paperless_call(c.inbox_count)}


def _doc_id(value) -> int:
    try:
        i = int(str(value))
    except (TypeError, ValueError):
        raise ApiError(404, "Unbekanntes Dokument.") from None
    if i <= 0 or i > 10 ** 12:
        raise ApiError(404, "Unbekanntes Dokument.")
    return i


def paperless_doc(home, doc_id, runner=None, fetch=None) -> dict:
    """Ein Dokument mit Daten, Notizen und Verweis zum Kopieren (V25, K5)."""
    c = paperless_client(home, runner, fetch)
    d = _paperless_call(c.document, _doc_id(doc_id))
    title = re.sub(r"[\[\]\n\r]", " ", d["title"] or "Dokument").strip()
    d["copy_link"] = f"[{title}]({d['link']})"
    return d


def paperless_preview(home, doc_id, runner=None, fetch=None):
    """Archivierte PDF über den Kern (die Oberfläche sieht nie Token oder Adresse mit Token)."""
    from . import paperless
    c = paperless_client(home, runner, fetch)
    return _paperless_call(c.preview, _doc_id(doc_id), paperless.PREVIEW_MAX)


def paperless_similar(home, doc_id, runner=None, fetch=None) -> dict:
    c = paperless_client(home, runner, fetch)
    return _paperless_call(c.similar, _doc_id(doc_id))


OPEN_CACHE_MAX = 200 * 1024 * 1024


def _open_cache_dir(home) -> Path:
    d = Path(home) / "paperless-vorschau"
    d.mkdir(parents=True, exist_ok=True)
    os.chmod(d, 0o700)
    return d


def _prune_open_cache(d: Path, limit: int, keep: Path) -> None:
    files = sorted((p for p in d.iterdir() if p.is_file() and not p.is_symlink()), key=lambda p: p.stat().st_mtime)
    total = sum(p.stat().st_size for p in files)
    for p in files:
        if total <= limit:
            break
        if p == keep:
            continue
        total -= p.stat().st_size
        try:
            p.unlink()
        except OSError:
            pass


def paperless_open(home, doc_id, opener, runner=None, fetch=None, limit: int = OPEN_CACHE_MAX) -> dict:
    """„In Vorschau öffnen“: Datei in den Zwischenspeicher der App-Daten (höchstens 200 MB, älteste fallen weg)."""
    i = _doc_id(doc_id)
    data, ctype = paperless_preview(home, i, runner, fetch)
    c = paperless_client(home, runner, fetch)
    try:
        title = _paperless_call(c.document, i)["title"]
    except ApiError:
        title = ""
    name = re.sub(r"[^\w .-]", "_", unicodedata.normalize("NFC", title or ""))[:60].strip(" .") or "Dokument"
    ext = ".pdf" if ctype == "application/pdf" else (mimetypes.guess_extension(ctype) or ".bin")
    d = _open_cache_dir(home)
    p = d / f"paperless-{i} {name}{ext}"
    tmp = d / f".paperless-{i}.tmp"
    fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "wb") as f:
        f.write(data)
    os.replace(tmp, p)
    _prune_open_cache(d, limit, p)
    try:
        opener(str(p.absolute()))
    except OSError as e:
        raise ApiError(500, f"Konnte die Datei nicht öffnen: {e.strerror or e}") from None
    return {"ok": True, "size": len(data)}


def _paperless_connection(home, runner=None, fetch=None) -> dict:
    """Eintrag für die Anbindungen (V29). Blockiert nie: unbekannter Stand wird im Hintergrund geprüft."""
    import time as _t
    from . import keychain, paperless
    s = paperless.load_settings(home)
    base = {"name": "Paperless", "href": "#/einstellungen/paperless"}
    if not s["enabled"]:
        return dict(base, ok=None, status="Aus. Einschalten unter Einstellungen → Paperless (nur lesen).")
    if not keychain.has_key(runner or keychain.run, service="paperless"):
        return dict(base, ok=False, status="Eingeschaltet, aber kein Token im Schlüsselbund.")
    with _pl_lock:
        st = dict(_pl_state)
    if not st["state"] or _t.monotonic() - st["time"] > 300:
        def check():
            try:
                paperless_check(home, runner, fetch)
            except ApiError:
                pass
        threading.Thread(target=check, daemon=True).start()
        if not st["state"]:
            return dict(base, ok=None, status="Eingeschaltet, Verbindung wird geprüft …")
    if st["state"] == "ok":
        return dict(base, ok=True, status="Erreichbar (nur lesen).")
    if st["state"] == "denied":
        return dict(base, ok=False, status="Paperless lehnt den Token ab.")
    return dict(base, ok=False, status="Nicht erreichbar. Die Notizsuche läuft trotzdem normal.")


# --- Eintrag einarbeiten ---------------------------------------------------------------------
ENTRY_TIMEOUT = 180
ENTRY_ARGS = ["--output-format", "json", "--json-schema", None, "--tools", "", "--no-session-persistence",
              "--permission-prompts", "none"]
_entry_jobs: dict = {}  # Kennung der Oberfläche → laufender Claude-Code-Prozess (für „Abbrechen“)
_entry_guard = threading.Lock()


def _entry_call(fn, *args, **kw):
    from . import backup, claude_api, claude_code, entry, keychain, vaultwrite
    try:
        return fn(*args, **kw)
    except entry.ProposalGone as e:
        raise ApiError(410, str(e)) from None
    except entry.EntryError as e:
        raise ApiError(422, str(e)) from None
    except vaultwrite.WriteConflict as e:
        raise ApiError(409, str(e)) from None
    except keychain.KeychainError as e:
        raise ApiError(409, str(e)) from None
    except (claude_code.ClaudeCodeError, claude_api.ApiCallError) as e:
        raise ApiError(502, str(e)) from None
    except backup.BackupTooLarge as e:
        raise ApiError(500, str(e)) from None
    except ValueError as e:
        raise ApiError(400, str(e)) from None
    except OSError as e:
        raise ApiError(500, f"Dateifehler: {e.strerror or e}") from None


def _entry_ask(home, engine: str, job, runner=None, urlopen=None):
    """Liefert ask(prompt, schema, system, cwd) für Claude Code oder die API."""
    import urllib.request
    from . import claude_api, claude_code, entry, keychain, prompt
    if engine == "api":
        key = _entry_call(keychain.get_key, runner or keychain.run)
        model = prompt.load_settings(home)["model"]
        return lambda text, schema, system, cwd: claude_api.ask_json(key, model, system, text, schema,
                                                                     urlopen or urllib.request.urlopen)
    path = claude_path(home, runner)
    if not path:
        return None

    def ask(text, schema, system, cwd):
        args = list(ENTRY_ARGS)
        args[args.index(None)] = json.dumps(schema, separators=(",", ":"))

        def register(proc):
            if job:
                with _entry_guard:
                    _entry_jobs[job] = proc
        try:
            data = claude_code.run_json(path, cwd, system + "\n\n" + text, args, ENTRY_TIMEOUT, on_start=register)
        finally:
            if job:
                with _entry_guard:
                    _entry_jobs.pop(job, None)
        return entry.parse_json_answer(data)
    return ask


def _job(body):
    j = body.get("job") if isinstance(body, dict) else None
    return j if isinstance(j, str) and re.match(r"^[A-Za-z0-9_-]{8,64}$", j) else None


def entry_propose(home, vault_id: str, note_id: str, body, runner=None, urlopen=None, clock=None) -> dict:
    """Body: {"entry", "with_time", "engine"?: claude_code|api, "job"?}. Fehlt Claude Code → {"ask": "no_claude"}."""
    from . import entry, keychain, settings
    v = _vault(home, vault_id)
    if not isinstance(body, dict):
        raise ApiError(400, "Ungültige Anfrage.")
    _, meta, _ = _read_note(home, vault_id, note_id)
    engine = body.get("engine") if body.get("engine") in settings.ENGINES else settings.load(home)["entry_engine"]
    ask = _entry_ask(home, engine, _job(body), runner, urlopen)
    if ask is None:
        return {"ask": "no_claude", "key": keychain.has_key(runner or keychain.run)}
    res = _entry_call(entry.propose, home, v.id, Path(v.path), meta["path"], body.get("entry"),
                      body.get("with_time") is True, ask, clock or _clock(), v.intake_heading)
    res["engine"] = engine
    return res


def intake_view(home, vault_id: str, note_id=None, folder=None) -> dict:
    """Stufe 8b (9): Aufnahmeregel für eine Notiz bzw. einen Ordner (nächstgelegene CLAUDE.md/AGENTS.md).
    Ohne Notiz: Ordner der Schnellerfassung (Posteingang). Ergebnis: {heading, text, path} oder {} (aus/fehlt)."""
    from . import entry, vaultwrite
    v = _vault(home, vault_id)
    if not v.intake_heading:
        return {"off": True}
    if isinstance(note_id, str) and note_id:
        db = _require_index(home, vault_id)
        meta = note_meta(db, _nfc(note_id))
        if meta is None:
            raise ApiError(404, STALE)
        rel = meta["path"]
    else:
        base = folder if isinstance(folder, str) and folder.strip() else v.inbox_dir
        try:
            base = vaultwrite.check_folder(base) if base.strip().strip("/") else ""
        except ValueError:
            raise ApiError(400, "Ungültiger Ordner.") from None
        rel = f"{base}/_.md" if base else "_.md"
    found = entry.intake_section(entry.rules_for(Path(v.path), rel), v.intake_heading)
    return found or {"missing": True, "heading": v.intake_heading}


def entry_accept(home, vault_id: str, note_id: str, body, clock=None) -> dict:
    from . import entry
    v = _vault(home, vault_id)
    if not isinstance(body, dict) or not isinstance(body.get("expected"), str):
        raise ApiError(400, "Ungültige Anfrage.")
    _read_note(home, vault_id, note_id)
    return _entry_call(entry.accept, home, v.id, Path(v.path), body.get("id"), body["expected"], clock or _clock())


def entry_append(home, vault_id: str, note_id: str, body, clock=None) -> dict:
    from . import entry
    v = _vault(home, vault_id)
    if not isinstance(body, dict):
        raise ApiError(400, "Ungültige Anfrage.")
    _, meta, _ = _read_note(home, vault_id, note_id)
    return _entry_call(entry.append, home, v.id, Path(v.path), meta["path"], body.get("entry"),
                       body.get("with_time") is True, body.get("expected"), clock or _clock())


def entry_cancel(home, body) -> dict:
    """Bricht einen laufenden Vorschlag ab (job) oder verwirft einen fertigen (id)."""
    from . import claude_code, entry
    job = _job(body)
    if job:
        with _entry_guard:
            proc = _entry_jobs.pop(job, None)
        if proc is not None:
            claude_code.stop_group(proc, grace=2)
    if isinstance(body, dict) and isinstance(body.get("id"), str):
        entry.cancel(body["id"])
    return {"ok": True}


# --- Kommentare (Stufe 7) -------------------------------------------------------------------------
def _comment_call(fn, *args, **kw):
    from . import comments, vaultwrite
    try:
        return fn(*args, **kw)
    except comments.CommentError as e:
        raise ApiError(400, str(e)) from None
    except vaultwrite.WriteConflict as e:
        raise ApiError(409, str(e)) from None
    except FileNotFoundError as e:
        raise ApiError(404, str(e) or "Nicht gefunden.") from None
    except ValueError as e:
        raise ApiError(400, str(e)) from None
    except OSError as e:
        raise ApiError(500, f"Dateifehler: {e.strerror or e}") from None


def _read_text(root: Path, rel: str):
    """Text einer Notiz im Tresor oder None (fehlt, Verknüpfung, zu groß)."""
    from . import comments
    p = _disk_path(root, rel)
    if p is None or not p.is_file() or _has_symlink(root, p) or not _inside(root, p):
        return None
    try:
        if p.stat().st_size > comments.NOTE_MAX:
            return None
        return p.read_bytes().decode("utf-8", errors="replace")
    except OSError:
        return None


def _comment_note(home, vault_id: str, note_id):
    """(Tresor, Pfad der Notiz, Text) einer eingelesenen Notiz; 404, wenn sie fehlt."""
    if not isinstance(note_id, str) or not note_id:
        raise ApiError(400, "Ungültige Anfrage.")
    v = _vault(home, vault_id)
    db = _require_index(home, vault_id)
    meta = note_meta(db, _nfc(note_id))
    if meta is None:
        raise ApiError(404, STALE)
    text = _read_text(Path(v.path), meta["path"])
    if text is None:
        raise ApiError(404, STALE)
    return v, meta["path"], text


def comments_view(home, vault_id: str, note_id) -> dict:
    from . import comments
    v, rel, text = _comment_note(home, vault_id, note_id)
    return _comment_call(comments.list_for, Path(v.path), v.comment_dir, rel, text)


_COMMENT_FILTERS = ("offen", "erledigt", "verworfen", "alle")


def comments_all(home, vault_id: str, status) -> dict:
    from . import comments
    v = _vault(home, vault_id)
    status = status if status in _COMMENT_FILTERS else "offen"
    root = Path(v.path)
    db = _db(home, vault_id)
    titles = {n["id"]: n["title"] for n in list_notes(db)}
    res = _comment_call(comments.list_all, root, v.comment_dir, status, lambda rel: _read_text(root, rel))
    for g in res["groups"]:
        nid = g["note"][:-3] if g["note"].lower().endswith(".md") else g["note"]
        g["id"] = nid if nid in titles else ""
        g["title"] = titles.get(nid, g["note"])
    res["status"] = status
    return res


def comment_add(home, vault_id: str, body, clock=None) -> dict:
    """Body: {note, quote, line, line_end, text, fp}. Schreibt nur in die Kommentar-Datei (V8, V11)."""
    from . import comments
    if not isinstance(body, dict) or not isinstance(body.get("text"), str):
        raise ApiError(400, "Ungültige Anfrage.")
    v, rel, text = _comment_note(home, vault_id, body.get("note"))
    quote = body.get("quote") if isinstance(body.get("quote"), str) else ""
    return _comment_call(comments.add, Path(v.path), v.comment_dir, rel, text, quote, body.get("line"),
                         body.get("line_end"), body["text"], (clock or _clock())(), body.get("fp") or "")


def comments_orphan_dismiss(home, vault_id: str, body, clock=None) -> dict:
    """Stufe 8b (7): alle offenen Kommentare zu einer Notiz verwerfen, die es nicht mehr gibt („Notiz fehlt“).
    Body: {"note": Pfad der Notiz}. Gibt es die Notiz noch, wird nichts geändert (409)."""
    from . import comments
    if not isinstance(body, dict) or not isinstance(body.get("note"), str) or not body["note"].strip():
        raise ApiError(400, "Ungültige Anfrage.")
    v = _vault(home, vault_id)
    root = Path(v.path)
    rel = _nfc(body["note"].strip())
    if _read_text(root, rel) is not None:
        raise ApiError(409, "Die Notiz gibt es noch. Kommentare bitte dort bearbeiten.")
    ids = _comment_call(comments.dismiss_open, root, v.comment_dir, rel, (clock or _clock())())
    return {"dismissed": len(ids), "ids": ids}


_KID = re.compile(r"^k-[0-9a-f]{4}$")


def comment_update(home, vault_id: str, kid: str, body, clock=None) -> dict:
    """Body: {note, fp, text?, status?}. Ändert nur die Kommentar-Datei, gelöscht wird nie."""
    from . import comments
    if not isinstance(body, dict) or not _KID.match(kid or "") or not isinstance(body.get("fp"), str):
        raise ApiError(400, "Ungültige Anfrage.")
    v, rel, text = _comment_note(home, vault_id, body.get("note"))
    root, fp = Path(v.path), body["fp"]
    if isinstance(body.get("text"), str):
        fp = _comment_call(comments.update_text, root, v.comment_dir, rel, kid, body["text"], fp)
    if isinstance(body.get("status"), str):
        fp = _comment_call(comments.set_status, root, v.comment_dir, rel, kid, body["status"], (clock or _clock())(), fp)
    return _comment_call(comments.list_for, root, v.comment_dir, rel, text)


# --- Kommentare umsetzen (Stufe 7, V12–V17) -------------------------------------------------------
def _link_titles(db: Path, note_id: str) -> list:
    return [x["title"] for x in outlinks(db, note_id)][:50]


def revise_propose(home, vault_id: str, body, runner=None, urlopen=None, clock=None) -> dict:
    """Body: {"note", "ids": [k-…], "extra"?, "engine"?, "job"?}. Fehlt Claude Code → {"ask": "no_claude"}."""
    from . import keychain, revise, settings
    if not isinstance(body, dict) or not isinstance(body.get("ids"), list):
        raise ApiError(400, "Ungültige Anfrage.")
    v, rel, _ = _comment_note(home, vault_id, body.get("note"))
    db = _db(home, vault_id)
    engine = body.get("engine") if body.get("engine") in settings.ENGINES else settings.load(home)["entry_engine"]
    ask = _entry_ask(home, engine, _job(body), runner, urlopen)
    if ask is None:
        return {"ask": "no_claude", "key": keychain.has_key(runner or keychain.run)}
    res = _entry_call(revise.propose, home, v.id, Path(v.path), rel, v.comment_dir, body["ids"], body.get("extra"),
                      _link_titles(db, body["note"]), ask, clock or _clock())
    res["engine"] = engine
    return res


def revise_accept(home, vault_id: str, body, clock=None) -> dict:
    from . import revise
    v = _vault(home, vault_id)
    if not isinstance(body, dict) or not isinstance(body.get("expected"), str):
        raise ApiError(400, "Ungültige Anfrage.")
    res = _entry_call(revise.accept, home, v.id, Path(v.path), body.get("id"), body["expected"], clock or _clock())
    reindex(home, vault_id, force=True)
    return res


def revise_handoff(home, vault_id: str, body, runner=None, clock=None) -> dict:
    """Body: {"note", "ids", "prompt"?, "level"?, "skip_backup"?, "preview"?}. Startet den Hintergrund-Lauf im
    Tresor (Sicherung vorher). preview: nur den fertigen Auftrag liefern."""
    from . import revise, settings
    if not isinstance(body, dict) or not isinstance(body.get("ids"), list):
        raise ApiError(400, "Ungültige Anfrage.")
    v, rel, text = _comment_note(home, vault_id, body.get("note"))
    root = Path(v.path)
    items = _comment_call(revise.selected_comments, root, v.comment_dir, rel, text, body["ids"])
    if not items:
        raise ApiError(400, "Keine offenen Kommentare ausgewählt.")
    prompt_text = revise.handoff_prompt(rel, items)
    if body.get("preview"):
        return {"prompt": prompt_text, "level": settings.load(home)["handoff_level"], "ids": [c["id"] for c in items]}
    level = body.get("level", "bearbeiten")
    if level not in settings.LEVELS:
        raise ApiError(400, "Unbekannte Rechte-Stufe.")
    text_in = body.get("prompt") if isinstance(body.get("prompt"), str) and body["prompt"].strip() else prompt_text
    title = "Kommentare: " + posixpath.basename(rel)[:-3] if rel.lower().endswith(".md") else "Kommentare: " + rel
    before = None if body.get("skip_backup") else _backup_before(home, v, root, "", f"vor Auftrag: {title}")
    meta = {"comments": {"note": rel, "ids": [c["id"] for c in items], "done": False}}
    res = _start_run(home, v, root, "", title, text_in, level, before, clock or _clock(), runner, meta=meta)
    res["mode"] = "background"
    return res


def run_comments_done(home, run_id: str, clock=None) -> dict:
    """„Kommentare als erledigt markieren“ nach einem Hintergrund-Lauf (nur auf Klick, V17)."""
    from . import comments, runs
    data = _run_data(home, run_id)
    info = (data.get("meta") or {}).get("comments")
    if not isinstance(info, dict) or not isinstance(info.get("ids"), list):
        raise ApiError(400, "Zu diesem Lauf gehören keine Kommentare.")
    if data.get("status") == "running":
        raise ApiError(409, "Der Lauf ist noch nicht fertig.")
    v = _vault(home, data.get("vault", ""))
    done = _comment_call(comments.mark_done, Path(v.path), v.comment_dir, info["note"], info["ids"],
                         (clock or _clock())())
    _run_call(runs.set_meta, home, run_id, "comments", dict(info, done=True))
    return {"done": done}


# --- Zurücknehmen (Stufe 7, K5) -------------------------------------------------------------------
def undo(home, vault_id: str, body, clock=None) -> dict:
    """Body: {"backup", "path", "fp", "comments"?: [k-…]}. Holt die Einzelsicherung zurück, wenn die Datei seit dem
    Schreiben unverändert ist, und macht die dabei erledigten Kommentare wieder offen."""
    from . import backup, comments
    if (not isinstance(body, dict) or not isinstance(body.get("backup"), str) or not isinstance(body.get("path"), str)
            or not isinstance(body.get("fp"), str)):
        raise ApiError(400, "Ungültige Anfrage.")
    v = _vault(home, vault_id)
    root = Path(v.path)
    clk = clock or _clock()
    res = _backup_call(backup.undo, home, v.id, body["backup"], root, body["path"], body["fp"], clk)
    reopened = []
    ids = [k for k in (body.get("comments") or []) if isinstance(k, str) and _KID.match(k)]
    if ids:
        f, fp = _comment_call(comments.load, root, v.comment_dir, res["path"])
        todo = [c.id for c in f.comments if c.id in ids and c.status == "erledigt"]
        if todo:
            _comment_call(comments.set_status, root, v.comment_dir, res["path"], todo, "offen", clk(), fp)
            reopened = todo
    reindex(home, vault_id, force=True)
    res["reopened"] = reopened
    return res


# --- KI-Prüfung auf Widersprüche (Stufe 7, V18–V25) ----------------------------------------------
def _check_call(fn, *args, **kw):
    from . import check, comments, vaultwrite
    try:
        return fn(*args, **kw)
    except check.CheckError as e:
        raise ApiError(409, str(e)) from None
    except comments.CommentError as e:
        raise ApiError(422, str(e)) from None
    except vaultwrite.WriteConflict as e:
        raise ApiError(409, str(e)) from None
    except ValueError as e:
        raise ApiError(400, str(e)) from None
    except OSError as e:
        raise ApiError(500, f"Dateifehler: {e.strerror or e}") from None


def _check_targets(home, v, db, body) -> list:
    """Einzelne Notiz (body.note) oder die geänderten Notizen (höchstens check_max)."""
    from . import check
    note = body.get("note") if isinstance(body, dict) else None
    if note:
        meta = note_meta(db, _nfc(str(note)))
        if meta is None:
            raise ApiError(404, STALE)
        return [meta["path"]]
    return check.changed_notes(home, v.id, Path(v.path), db, v.check_max)["notes"]


def _check_engine(home, body) -> tuple:
    from . import prompt, settings
    engine = body.get("engine") if isinstance(body, dict) and body.get("engine") in settings.ENGINES \
        else settings.load(home)["entry_engine"]
    return engine, prompt.load_settings(home)["model"] if engine == "api" else ""


def check_overview(home, vault_id: str) -> dict:
    """Kopf der KI-Prüfung auf der Seite Pflege: Zahl der geänderten Notizen, letzte Berichte, Ausgeblendete."""
    from . import check
    v = _vault(home, vault_id)
    db = _require_index(home, vault_id)
    changed = _check_call(check.changed_notes, home, v.id, Path(v.path), db, v.check_max)
    c = check.active()
    engine, model = _check_engine(home, {})
    return {"changed": len(changed["notes"]), "changed_total": changed["total"], "max": v.check_max,
            "reports": check.list_reports(home, v.id), "ignored": len(check.load_ignored(home, v.id)),
            "active": c.summary() if c is not None else None, "engine": engine, "model": model}


def check_estimate(home, vault_id: str, body) -> dict:
    from . import check
    v = _vault(home, vault_id)
    db = _require_index(home, vault_id)
    rels = _check_targets(home, v, db, body if isinstance(body, dict) else {})
    engine, model = _check_engine(home, body)
    return _check_call(check.estimate, Path(v.path), db, rels, engine, model)


def check_start(home, vault_id: str, body, runner=None, urlopen=None, clock=None) -> dict:
    """Body: {"note"?, "engine"?}. Fehlt Claude Code → {"ask": "no_claude"}."""
    from . import check, keychain
    v = _vault(home, vault_id)
    db = _require_index(home, vault_id)
    body = body if isinstance(body, dict) else {}
    rels = _check_targets(home, v, db, body)
    engine, model = _check_engine(home, body)
    ask = _entry_ask(home, engine, None, runner, urlopen)
    if ask is None:
        return {"ask": "no_claude", "key": keychain.has_key(runner or keychain.run)}
    return _check_call(check.start, home, v.id, Path(v.path), db, rels, ask, clock or _clock(), engine, model)


def checks_active(home) -> dict:
    """Laufende Prüfung (Seitenleiste) und ob die Hülle bei Ende eine Mitteilung zeigen soll."""
    from . import check, settings
    c = check.active()
    return {"active": c.summary() if c is not None else None, "notify": settings.load(home)["notify"]}


def check_view(home, check_id: str) -> dict:
    from . import check
    data = check.status(home, check_id)
    if data is None:
        raise ApiError(404, "Diesen Prüfbericht gibt es nicht (mehr).")
    return data


def check_cancel(home, check_id: str) -> dict:
    from . import check
    return {"ok": check.cancel(check_id)}


def _check_finding_vault(home, check_id: str):
    data = check_view(home, check_id)
    return _vault(home, data.get("vault", ""))


def check_finding_comment(home, check_id: str, n: str, clock=None) -> dict:
    from . import check
    v = _check_finding_vault(home, check_id)
    num = int(n) if str(n).isdigit() else -1
    return _check_call(check.to_comment, home, v.id, Path(v.path), v.comment_dir, check_id, num,
                       (clock or _clock())())


def check_finding_ignore(home, check_id: str, n: str, clock=None) -> dict:
    from . import check
    v = _check_finding_vault(home, check_id)
    num = int(n) if str(n).isdigit() else -1
    return _check_call(check.ignore, home, v.id, check_id, num, (clock or _clock())())


def check_ignored(home, vault_id: str) -> dict:
    from . import check
    v = _vault(home, vault_id)
    return {"items": check.ignored_list(home, v.id)}


def check_unignore(home, vault_id: str, key: str) -> dict:
    from . import check
    v = _vault(home, vault_id)
    if not isinstance(key, str) or not re.match(r"^[0-9a-f]{32}$", key):
        raise ApiError(400, "Ungültige Anfrage.")
    return _check_call(check.unignore, home, v.id, key)


# --- Kalender nur lesen (Stufe 7, K9, V26–V30) ---------------------------------------------------
CALENDAR_RUNNER = "auto"  # für Tests ersetzbar; "auto" = Hülle aus THEBRAIN_PDF_HELPER, None = keine Hülle


def _cal_runner(runner="auto"):
    from . import calendar
    r = CALENDAR_RUNNER if runner == "auto" else runner
    return calendar.default_runner() if r == "auto" else r


def _cal_call(fn, *args, **kw):
    from . import calendar
    try:
        return fn(*args, **kw)
    except calendar.CalendarError as e:
        raise ApiError(502, str(e)) from None
    except ValueError as e:
        raise ApiError(400, str(e)) from None


def calendar_settings(home, runner="auto", clock=None) -> dict:
    from . import calendar
    return calendar.state(home, _cal_runner(runner), clock or _clock())


def calendar_settings_save(home, body, runner="auto", clock=None) -> dict:
    from . import calendar, settings
    if not isinstance(body, dict) or set(body) - {"on", "ids"}:
        raise ApiError(400, "Ungültige Anfrage.")
    changes = {}
    if "on" in body:
        changes["calendar_on"] = body["on"]
    if "ids" in body:
        changes["calendar_ids"] = body["ids"]
    try:
        settings.save(home, changes)
    except ValueError as e:
        raise ApiError(400, str(e)) from None
    calendar.invalidate()
    return calendar_settings(home, runner, clock)


def calendar_refresh(home) -> dict:
    """Fenster kommt nach vorn: Termine beim nächsten Abruf neu lesen."""
    from . import calendar
    calendar.invalidate()
    return {"ok": True}


def calendar_day(home, day_iso: str, runner="auto", clock=None) -> dict:
    from . import calendar
    return _cal_call(calendar.day, home, day_iso, _cal_runner(runner), clock or _clock())


def calendar_search(home, q: str, vault_id: str = "", runner="auto", clock=None) -> dict:
    """⌘K-Gruppe „Termine“. Mit Tresor: zu jedem Termin die Tagesnotiz, falls es sie gibt."""
    from . import calendar
    res = calendar.search(home, q, _cal_runner(runner), clock or _clock())
    if vault_id and res["events"]:
        v = _vault(home, vault_id)
        folder = v.daily_dir or v.inbox_dir
        db = _db(home, vault_id)
        for e in res["events"]:
            nid = posixpath.join(folder, e["start"][:10]) if folder else e["start"][:10]
            e["daily"] = nid if note_meta(db, nid) else ""
    return res


def calendar_append(home, vault_id: str, note_id: str, body, runner="auto", clock=None) -> dict:
    """„Als Liste einfügen“ (V28): Termine des Tages über „Unten anhängen“ (Einzelsicherung, erst nach dem Klick)."""
    from . import calendar
    if not isinstance(body, dict) or not isinstance(body.get("date"), str) or not isinstance(body.get("expected"), str):
        raise ApiError(400, "Ungültige Anfrage.")
    res = calendar_day(home, body["date"], runner, clock)
    if res["status"] != "ok" or not res["events"]:
        raise ApiError(409, "Für diesen Tag gibt es keine Termine.")
    out = entry_append(home, vault_id, note_id, {"entry": calendar.as_list(res["events"]), "with_time": False,
                                                "expected": body["expected"]}, clock)
    reindex(home, vault_id, force=True)
    return out


def _calendar_connection(home) -> dict:
    """Eintrag für die Anbindungen (V30). Liest höchstens einmal je 15 Minuten über die Hülle."""
    from . import calendar
    runner = _cal_runner()
    st = calendar.state(home, runner, _clock()) if runner is not None else {"status": "unavailable", "on": False}
    text = {
        "unavailable": "Nur in der Mac-App.",
        "off": "Aus. Einschalten unter Einstellungen → Kalender.",
        "ok": "Erlaubt (nur lesen).",
        "denied": "Nicht erlaubt (Systemeinstellungen → Datenschutz & Sicherheit → Kalender).",
        "notDetermined": "Noch nicht erlaubt. Unter Einstellungen → Kalender „Zugriff erlauben“.",
        "error": "Lesen fehlgeschlagen.",
    }.get(st["status"], "Unbekannt.")
    return {"name": "Kalender", "ok": st["status"] == "ok", "href": "#/einstellungen/kalender", "status": text}
