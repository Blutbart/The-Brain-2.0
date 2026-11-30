"""Automatisches Neu-Einlesen: erkennt Dateiänderungen im Tresor ohne Inhalte zu lesen.

Der Kern fragt in festen Abständen nur Verzeichnisse und Dateiangaben (Größe, Änderungszeit) ab.
Neu eingelesen wird erst, wenn sich etwas geändert hat und eine Prüfung lang Ruhe ist
(so wird eine Datei, die gerade geschrieben wird, nicht halb eingelesen).
"""
import hashlib
import logging
import os
import threading
from pathlib import Path
from typing import Callable

from .config import effective_exclude, load_registry
from .scan import scan_vault

INTERVAL = 4.0
log = logging.getLogger("thebrain")


def signature(root: Path, exclude, extra=()) -> str:
    """Fingerabdruck über Pfad, Größe und Änderungszeit aller Notizen und Anhänge."""
    try:
        scan = scan_vault(Path(root), exclude, extra_exclude_files=extra)
    except OSError:
        return "fehlt"
    h = hashlib.sha256()
    for rel in scan.notes + scan.assets:
        disk = scan.disk_paths.get(rel, rel)
        try:
            st = os.stat(os.path.join(root, disk))
        except OSError:
            continue
        h.update(f"{rel}\0{st.st_size}\0{st.st_mtime_ns}\n".encode("utf-8", "surrogatepass"))
    return h.hexdigest()


class Watcher:
    """tick() prüft alle Tresore mit watch = True. reindex(vault_id) liefert True, wenn eingelesen wurde."""

    def __init__(self, home: Path, reindex: Callable[[str], bool], sig=signature):
        self.home = Path(home)
        self.reindex = reindex
        self.sig = sig
        self.indexed: dict = {}  # Tresor -> Signatur beim letzten Einlesen
        self.pending: dict = {}  # Tresor -> geänderte Signatur, wartet auf Ruhe

    def tick(self) -> list:
        """Eine Prüfrunde. Liefert die Tresore, die neu eingelesen wurden."""
        done = []
        try:
            vaults = load_registry(self.home)
        except ValueError:
            return done
        ids = set()
        for v in vaults:
            ids.add(v.id)
            if not v.watch:
                self.indexed.pop(v.id, None)
                self.pending.pop(v.id, None)
                continue
            extra = [v.catalog_path] if v.catalog_path else []
            s = self.sig(Path(v.path), effective_exclude(v), extra)
            known = self.indexed.get(v.id)
            if known is None:
                self.indexed[v.id] = s  # erster Blick: der Kern liest beim Start ohnehin ein
                continue
            if s == known:
                self.pending.pop(v.id, None)
                continue
            if self.pending.get(v.id) != s:
                self.pending[v.id] = s  # geändert, eine Runde Ruhe abwarten
                continue
            if self.reindex(v.id):
                self.indexed[v.id] = s
                self.pending.pop(v.id, None)
                done.append(v.id)
        for gone in set(self.indexed) - ids:
            self.indexed.pop(gone, None)
            self.pending.pop(gone, None)
        return done

    def forget(self, vault_id: str) -> None:
        """Nach eigenem Einlesen: beim nächsten tick() neu als Ausgangsstand nehmen."""
        self.indexed.pop(vault_id, None)
        self.pending.pop(vault_id, None)


def run(watcher: Watcher, stop: threading.Event, interval: float = INTERVAL) -> None:
    while not stop.wait(interval):
        try:
            for vid in watcher.tick():
                log.info("Tresor %s nach Dateiänderung neu eingelesen", vid)
        except Exception:  # der Wächter darf den Kern nie mitreißen
            log.exception("Fehler beim Prüfen auf Dateiänderungen")
