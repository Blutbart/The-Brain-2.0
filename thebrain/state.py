"""Zustand der Oberfläche (aktiver Tresor, zuletzt geöffnet) in app_home/ui-state.json.

„Zuletzt geöffnet“ wird nur für eingebundene Tresore gemerkt, höchstens MAX_VAULTS Einträge.

Liegt serverseitig, weil der Port bei jedem Start wechselt und Browser-Speicher dadurch verloren ginge.
"""
import json
import os
import tempfile
from pathlib import Path

from .config import load_registry

MAX_RECENT = 20
MAX_VAULTS = 50


def _known_vaults(home: Path):
    """Kennungen der eingebundenen Tresore; None, wenn vaults.json fehlerhaft ist (dann nichts verwerfen)."""
    try:
        return {v.id for v in load_registry(home)}
    except ValueError:
        return None


def _clean(data, known=None) -> dict:
    out = {"active_vault": "", "recent": {}}
    if not isinstance(data, dict):
        return out
    av = data.get("active_vault")
    if isinstance(av, str):
        out["active_vault"] = av[:200]
    recent = data.get("recent")
    if isinstance(recent, dict):
        for vid, ids in recent.items():
            if len(out["recent"]) >= MAX_VAULTS:
                break
            if not (isinstance(vid, str) and isinstance(ids, list)):
                continue
            if known is not None and vid not in known:
                continue
            out["recent"][vid[:200]] = [i for i in ids if isinstance(i, str)][:MAX_RECENT]
    return out


def load_state(home: Path) -> dict:
    f = Path(home) / "ui-state.json"
    try:
        return _clean(json.loads(f.read_text(encoding="utf-8")), _known_vaults(home))
    except (OSError, ValueError):
        return _clean(None)


def save_state(home: Path, data: dict) -> dict:
    home = Path(home)
    home.mkdir(parents=True, exist_ok=True)
    clean = _clean(data, _known_vaults(home))
    fd, tmp = tempfile.mkstemp(dir=home, prefix=".ui-state-", suffix=".tmp")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            json.dump(clean, f, ensure_ascii=False, sort_keys=True, indent=1)
        os.replace(tmp, home / "ui-state.json")
    except BaseException:
        if os.path.exists(tmp):
            os.unlink(tmp)
        raise
    return clean
