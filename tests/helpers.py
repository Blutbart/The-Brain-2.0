"""Hilfsfunktionen für Tests."""
from pathlib import Path


def make_vault(root: Path, files: dict) -> Path:
    """Legt Dateien unter root an (Unterordner automatisch)."""
    root = Path(root)
    root.mkdir(parents=True, exist_ok=True)
    for rel, content in files.items():
        p = root / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        if isinstance(content, bytes):
            p.write_bytes(content)
        else:
            p.write_text(content, encoding="utf-8")
    return root
