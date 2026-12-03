"""Scanner: findet Notizen im Tresor. Liest nur Verzeichnisse, nie Inhalte."""
import fnmatch
import os
import stat
import unicodedata
from dataclasses import dataclass, field
from pathlib import Path
from typing import Sequence


ASSET_EXT = (".png", ".jpg", ".jpeg", ".gif", ".webp", ".svg", ".heic", ".pdf")


@dataclass
class ScanResult:
    notes: list = field(default_factory=list)
    assets: list = field(default_factory=list)
    skipped: list = field(default_factory=list)
    # NFC-Pfad -> echter Pfad auf der Platte, nur wo beide verschieden sind (Linux; macOS liefert NFD)
    disk_paths: dict = field(default_factory=dict)


def _nfc(s: str) -> str:
    return unicodedata.normalize("NFC", s)


def _split_rules(exclude: Sequence[str]):
    root_dirs, dir_names, file_patterns = set(), set(), []
    for rule in exclude:
        if rule.startswith("/"):
            root_dirs.add(_nfc(rule.strip("/")))
        elif rule.endswith("/"):
            dir_names.add(_nfc(rule.rstrip("/")))
        elif rule:
            file_patterns.append(_nfc(rule))
    return root_dirs, dir_names, file_patterns


def rule_matcher(rules: Sequence[str]):
    """Prüffunktion für Pfade im Tresor nach der Schreibweise der Ausschlüsse (Stufe 8b, Pflege-Ausschlüsse):
    „/pfad/“ = Ordner ab Tresor-Wurzel, „name/“ = Ordnername überall, sonst Muster für den Dateinamen."""
    root_dirs, dir_names, patterns = _split_rules([_nfc(r.strip()) for r in rules if isinstance(r, str)])

    def match(rel: str) -> bool:
        parts = _nfc(rel).split("/")
        dirs = parts[:-1]
        if any(d in dir_names for d in dirs):
            return True
        for k in range(1, len(dirs) + 1):
            if "/".join(dirs[:k]) in root_dirs:
                return True
        return any(fnmatch.fnmatchcase(parts[-1], p) for p in patterns)
    return match


def scan_vault(root: Path, exclude: Sequence[str], extra_exclude_files: Sequence[str] = ()) -> ScanResult:
    root = Path(root)
    if not root.is_dir():
        raise FileNotFoundError(f"Tresor-Ordner nicht gefunden: {root}")
    root_dirs, dir_names, patterns = _split_rules(exclude)
    extra = {_nfc(e) for e in extra_exclude_files}
    notes, assets, skipped, disk_paths = [], [], [], {}

    for dirpath, dirnames, filenames in os.walk(root, followlinks=False):
        rel_dir = os.path.relpath(dirpath, root)
        rel_dir_disk = "" if rel_dir == "." else Path(rel_dir).as_posix()
        rel_dir = _nfc(rel_dir_disk)
        kept = []
        for d in sorted(dirnames):
            rel = f"{rel_dir}/{_nfc(d)}" if rel_dir else _nfc(d)
            if _nfc(d) in dir_names or rel in root_dirs:
                continue
            full = os.path.join(dirpath, d)
            if os.path.islink(full):
                skipped.append((rel, "symlink"))
                continue
            kept.append(d)
        dirnames[:] = kept
        for f in sorted(filenames):
            nf = _nfc(f)
            rel = f"{rel_dir}/{nf}" if rel_dir else nf
            if rel in extra or any(fnmatch.fnmatchcase(nf, p) for p in patterns):
                continue
            if f.endswith(".icloud"):
                skipped.append((rel, "icloud-platzhalter"))
                continue
            low = f.lower()
            is_note = low.endswith(".md")
            if not is_note and not low.endswith(ASSET_EXT):
                continue
            full = os.path.join(dirpath, f)
            if os.path.islink(full):
                skipped.append((rel, "symlink"))
                continue
            try:
                if not stat.S_ISREG(os.stat(full).st_mode):
                    skipped.append((rel, "keine-datei"))
                    continue
            except OSError:
                skipped.append((rel, "unlesbar"))
                continue
            if not os.access(full, os.R_OK):
                skipped.append((rel, "unlesbar"))
                continue
            (notes if is_note else assets).append(rel)
            real = f"{rel_dir_disk}/{f}" if rel_dir_disk else f
            if real != rel:
                disk_paths[rel] = real
    return ScanResult(notes=sorted(notes), assets=sorted(assets), skipped=sorted(skipped), disk_paths=disk_paths)
