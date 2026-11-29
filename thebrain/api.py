"""Daten-Schicht für die Oberfläche. Ohne HTTP: jede Funktion liefert dict/list oder wirft ApiError."""
import json
import mimetypes
import os
import posixpath
import threading
import time
import unicodedata
from dataclasses import asdict
from pathlib import Path
from urllib.parse import quote

from . import config
from .indexer import run_index
from .note import parse_note
from .render import RenderContext, esc, render_markdown
from .store import (MARK_END, MARK_START, asset_exists, backlinks, list_notes, load_link_index, note_meta,
                    schema_version, search)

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
        "catalog": bool(v.catalog_path), "indexed": schema_version(_db(home, v.id)) > 0,
        "report": _report(home, v.id),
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


_UPDATE_KEYS = ("name", "exclude", "cluster_depth", "cluster_min_size", "catalog")


def update_vault(home, vault_id: str, changes: dict) -> dict:
    if not isinstance(changes, dict):
        raise ApiError(400, "Ungültige Änderung.")
    kw = {k: changes[k] for k in _UPDATE_KEYS if k in changes}
    try:
        v = config.update_vault(home, vault_id, **kw)
    except KeyError as e:
        raise ApiError(404, e.args[0]) from None
    except (ValueError, TypeError, AttributeError) as e:
        raise ApiError(400, str(e)) from None
    return _vault_dict(home, v)


def remove_vault(home, vault_id: str) -> None:
    try:
        config.remove_vault(home, vault_id)
    except KeyError as e:
        raise ApiError(404, e.args[0]) from None
    _last_run.pop((str(home), vault_id), None)
    with _locks_guard:
        _progress.pop((str(home), vault_id), None)


_locks: dict = {}
_last_run: dict = {}
_progress: dict = {}  # (home, vault_id) -> {"running", "done", "total"}
_locks_guard = threading.Lock()


def progress_view(home, vault_id: str) -> dict:
    """Stand des Einlesens für die Fortschrittsanzeige."""
    _vault(home, vault_id)
    with _locks_guard:
        p = _progress.get((str(home), vault_id))
        return dict(p) if p else {"running": False, "done": 0, "total": 0}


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
        return {"skipped": False, "report": data}
    finally:
        with _locks_guard:
            if key in _progress:
                _progress[key]["running"] = False
        lock.release()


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
    return finish(root)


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


def note_view(home, vault_id: str, note_id: str) -> dict:
    v = _vault(home, vault_id)
    db = _require_index(home, vault_id)
    note_id = _nfc(note_id or "")
    meta = note_meta(db, note_id)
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
    note = parse_note(meta["path"], raw, v.title_keys, v.tag_keys)
    ctx = RenderContext(source_id=note.id, links=load_link_index(db),
                        file_base=f"/api/v/{quote(vault_id, safe='')}/file/")
    r = render_markdown(note.body, ctx)
    return {
        "id": note.id, "title": note.title, "path": note.path, "folder": posixpath.dirname(note.path),
        "tags": note.tags, "properties": [[k, _prop_text(val)] for k, val in note.frontmatter.items()],
        "html": r.html, "headings": [list(h) for h in r.headings], "backlinks": backlinks(db, note.id),
        "warnings": note.warnings + r.warnings,
    }


def search_view(home, vault_id: str, q: str, limit: int = 20) -> list:
    _vault(home, vault_id)
    db = _require_index(home, vault_id)
    out = []
    for h in search(db, q or "", limit=limit):
        snip = esc(h["snippet"]).replace(MARK_START, "<mark>").replace(MARK_END, "</mark>")
        out.append({"id": h["id"], "title": h["title"], "folder": posixpath.dirname(h["id"]), "snippet_html": snip})
    return out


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
