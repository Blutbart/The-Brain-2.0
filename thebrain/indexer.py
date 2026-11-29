"""Gesamtlauf: Tresor einlesen, Landkarte, Suchdatenbank und Katalog erzeugen."""
import os
import tempfile
import time
from dataclasses import dataclass, field
from pathlib import Path

from .catalog import CatalogConflict, render_catalog, write_catalog
from .config import get_vault, vault_data_dir
from .graph import build_graph, cluster_map, dump_json, resolve_links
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


def run_index(home: Path, vault_id: str) -> IndexReport:
    start = time.perf_counter()
    vault = get_vault(home, vault_id)
    root = Path(vault.path)
    extra = [vault.catalog_path] if vault.catalog_path else []
    scan = scan_vault(root, vault.exclude, extra_exclude_files=extra)
    skipped = list(scan.skipped)

    notes, warnings, seen = [], [], set()
    for rel in scan.notes:
        try:
            raw = (root / scan.disk_paths.get(rel, rel)).read_bytes()
        except OSError:
            skipped.append((rel, "unlesbar"))
            continue
        note = parse_note(rel, raw, vault.title_keys, vault.tag_keys)
        if note.id in seen:
            warnings.append(f"{note.path}: doppelte Notiz-Kennung „{note.id}“, übersprungen")
            skipped.append((rel, "doppelt"))
            continue
        seen.add(note.id)
        warnings.extend(f"{note.path}: {w}" for w in note.warnings)
        notes.append(note)

    res = resolve_links(notes)
    graph = build_graph(vault, notes, res)
    data_dir = vault_data_dir(home, vault.id)
    _write_if_changed(data_dir / "graph.json", dump_json(graph))
    clusters = cluster_map(notes, vault)
    build_store(data_dir / "index.sqlite", notes, clusters, edges=res.edges, assets=scan.assets)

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
