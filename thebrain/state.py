"""Zustand der Oberfläche (aktiver Tresor, zuletzt geöffnet) in app_home/ui-state.json.

Liegt serverseitig, weil der Port bei jedem Start wechselt und Browser-Speicher dadurch verloren ginge.
"""
import json
import os
import tempfile
from pathlib import Path

MAX_RECENT = 20


def _clean(data) -> dict:
    out = {"active_vault": "", "recent": {}}
    if not isinstance(data, dict):
        return out
    av = data.get("active_vault")
    if isinstance(av, str):
        out["active_vault"] = av[:200]
    recent = data.get("recent")
    if isinstance(recent, dict):
        for vid, ids in recent.items():
            if isinstance(vid, str) and isinstance(ids, list):
                out["recent"][vid[:200]] = [i for i in ids if isinstance(i, str)][:MAX_RECENT]
    return out


def load_state(home: Path) -> dict:
    f = Path(home) / "ui-state.json"
    try:
        return _clean(json.loads(f.read_text(encoding="utf-8")))
    except (OSError, ValueError):
        return _clean(None)


def save_state(home: Path, data: dict) -> dict:
    home = Path(home)
    home.mkdir(parents=True, exist_ok=True)
    clean = _clean(data)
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
