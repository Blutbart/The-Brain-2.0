"""Gesamtlauf: Tresor einlesen, Landkarte, Suchdatenbank und Katalog erzeugen."""
import os
import tempfile
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable, Optional

from .catalog import CatalogConflict, render_catalog, write_catalog
from .config import effective_exclude, get_vault, vault_data_dir
from .graph import build_graph, cluster_map, dump_json, resolve_links
from .layout import compute_layout
from .note import parse_note
from .scan import scan_vault
from .store import build_store


@dataclass
class IndexReport:
    notes: int = 0
    edges: int = 0
    broken: int = 0
    ambiguous: int = 0
    skipped: int = 0
    warnings: list = field(default_factory=list)
    catalog: str = "nicht gewünscht"
    seconds: float = 0.0


def _write_if_changed(path: Path, content: str) -> bool:
    if path.exists():
        try:
            if path.read_text(encoding="utf-8") == content:
                return False
        except (OSError, UnicodeDecodeError):
            pass
    fd, tmp = tempfile.mkstemp(dir=path.parent, prefix=".graph-", suffix=".tmp")
    try:
        with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as f:
            f.write(content)
        os.replace(tmp, path)
    except BaseException:
        if os.path.exists(tmp):
            os.unlink(tmp)
        raise
    return True


PROGRESS_STEP = 50


def run_index(home: Path, vault_id: str,
              progress: Optional[Callable[[int, int], None]] = None, today=None) -> IndexReport:
    """Liest den Tresor ein. progress(gelesen, gesamt) kommt am Anfang, alle PROGRESS_STEP Notizen und am Ende."""
    start = time.perf_counter()
    vault = get_vault(home, vault_id)
    root = Path(vault.path)
    extra = [vault.catalog_path] if vault.catalog_path else []
    scan = scan_vault(root, effective_exclude(vault), extra_exclude_files=extra)
    skipped = list(scan.skipped)

    total = len(scan.notes)
    if progress:
        progress(0, total)
    notes, warnings, seen = [], [], set()
    for done, rel in enumerate(scan.notes):  # done = bereits fertige Notizen
        if progress and done and done % PROGRESS_STEP == 0:
            progress(done, total)
        disk = root / scan.disk_paths.get(rel, rel)
        try:
            raw = disk.read_bytes()
            mtime = disk.stat().st_mtime
        except OSError:
            skipped.append((rel, "unlesbar"))
            continue
        note = parse_note(rel, raw, vault.title_keys, vault.tag_keys, review_key=vault.review_field)
        note.mtime = mtime
        if note.id in seen:
            warnings.append(f"{note.path}: doppelte Notiz-Kennung „{note.id}“, übersprungen")
            skipped.append((rel, "doppelt"))
            continue
        seen.add(note.id)
        warnings.extend(f"{note.path}: {w}" for w in note.warnings)
        notes.append(note)

    if progress and total:
        progress(total, total)
    res = resolve_links(notes)
    graph = build_graph(vault, notes, res)
    data_dir = vault_data_dir(home, vault.id)
    _write_if_changed(data_dir / "graph.json", dump_json(graph))
    _write_if_changed(data_dir / "layout.json", dump_json(compute_layout(graph)))
    clusters = cluster_map(notes, vault)
    build_store(data_dir / "index.sqlite", notes, clusters, edges=res.edges, assets=scan.assets)
    try:  # Stufe 8b: Wissenszuwachs (abgeleitet, nur App-Daten); ein Fehler darf das Einlesen nicht stören
        from datetime import date
        from . import growth
        growth.update(home, vault.id, [(n.id, n.words) for n in notes], len(res.edges), today or date.today())
    except (OSError, ValueError):
        warnings.append("Wissenszuwachs konnte nicht gespeichert werden")

    catalog = "nicht gewünscht"
    if vault.catalog_path:
        try:
            catalog = write_catalog(root, vault.catalog_path, render_catalog(graph, vault.catalog_top_n))
        except CatalogConflict as e:
            catalog = f"Konflikt: {e}"
        except OSError as e:
            catalog = f"Fehler: {e}"

    return IndexReport(
        notes=len(notes), edges=len(res.edges), broken=len(res.broken), ambiguous=len(res.ambiguous),
        skipped=len(skipped), warnings=sorted(warnings), catalog=catalog,
        seconds=time.perf_counter() - start,
    )
