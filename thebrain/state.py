"""Zustand der Oberfläche (aktiver Tresor, zuletzt geöffnet) in app_home/ui-state.json.

„Zuletzt geöffnet“ wird nur für eingebundene Tresore gemerkt, höchstens MAX_VAULTS Einträge.
Dazu Darstellung (appearance) und die gewählte Ansicht des Überblicks; ungültige Werte werden zum Standard.

Liegt serverseitig, weil der Port bei jedem Start wechselt und Browser-Speicher dadurch verloren ginge.
"""
import json
import os
import tempfile
from pathlib import Path

from .config import load_registry

MAX_RECENT = 20
MAX_VAULTS = 50
MAX_FAVORITES = 500
MAX_TRASH_MARKS = 500  # „zum Löschen vorgemerkt“ je Tresor (Stufe 8a), wie die Favoriten
MAX_OPEN_FOLDERS = 2000  # aufgeklappte Ordner je Tresor
MAX_CARE_HIDDEN = 2000  # Stufe 8b: ausgeblendete Pflege-Funde je Tresor („Art|Schlüssel“)
PROFILE_NAME_MAX = 40
# Darstellung (gilt für alle Tresore): erlaubte Werte, der erste ist der Standard
APPEARANCE = {
    "theme": ("system", "light", "dark"),
    "figure": ("brain", "ship", "reaper", "core", "custom"),
    "glow": ("orange", "blue"),
    "style": ("nebula", "stars"),
    "reading": ("medium", "small", "large"),  # Schriftgröße des Lesetexts
    "stars": ("normal", "few", "many"),  # Sterndichte im dunklen Himmel der Wolke
    "shape": ("ring", "band", "brain", "constellation"),  # Form der Wolke (Ring, Nebelband, Gehirn, Sternbilder)
}
OVERVIEW_MODES = ("cloud", "layers", "list")
# Knöpfe in der Seitenleiste, die man in den Einstellungen ausblenden kann
SIDEBAR_BUTTONS = ("capture", "daily", "review", "plans", "tasks", "recent", "orphans", "backups")


def _appearance(data) -> dict:
    data = data if isinstance(data, dict) else {}
    out = {k: (data.get(k) if data.get(k) in allowed else allowed[0]) for k, allowed in APPEARANCE.items()}
    out["motion"] = data["motion"] if isinstance(data.get("motion"), bool) else True
    out["counts"] = data["counts"] if isinstance(data.get("counts"), bool) else False  # Zahlen in der Wolke
    out["random"] = data["random"] if isinstance(data.get("random"), bool) else False  # Knopf „Zufällig“
    out["shooting"] = data["shooting"] if isinstance(data.get("shooting"), bool) else True  # Sternschnuppe
    out["today"] = data["today"] if isinstance(data.get("today"), bool) else True  # Stufe 8b: Heutiges leuchtet
    out["satellites"] = data["satellites"] if isinstance(data.get("satellites"), bool) else True  # Skills/MCP
    hidden = data.get("hidden") if isinstance(data.get("hidden"), list) else []
    out["hidden"] = sorted({h for h in hidden if isinstance(h, str) and h in SIDEBAR_BUTTONS})
    return out


def _profile(data) -> dict:
    """Profil unten in der Seitenleiste: Anzeigename und ob ein eigenes Bild (Avatar) da ist."""
    data = data if isinstance(data, dict) else {}
    name = data.get("name") if isinstance(data.get("name"), str) else ""
    name = " ".join(name.split())[:PROFILE_NAME_MAX]
    return {"name": name, "avatar": data["avatar"] if isinstance(data.get("avatar"), bool) else False}


def _known_vaults(home: Path):
    """Kennungen der eingebundenen Tresore; None, wenn vaults.json fehlerhaft ist (dann nichts verwerfen)."""
    try:
        return {v.id for v in load_registry(home)}
    except ValueError:
        return None


def _clean(data, known=None) -> dict:
    out = {"active_vault": "", "recent": {}, "favorites": {}, "trash_marks": {}, "open_folders": {}, "care_hidden": {}, "appearance": _appearance(None),
           "overview_mode": OVERVIEW_MODES[0], "profile": _profile(None)}
    if not isinstance(data, dict):
        return out
    out["profile"] = _profile(data.get("profile"))
    out["appearance"] = _appearance(data.get("appearance"))
    if data.get("overview_mode") in OVERVIEW_MODES:
        out["overview_mode"] = data["overview_mode"]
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
    out["favorites"] = _id_lists(data.get("favorites"), known, MAX_FAVORITES)
    out["trash_marks"] = _id_lists(data.get("trash_marks"), known, MAX_TRASH_MARKS)
    out["open_folders"] = _id_lists(data.get("open_folders"), known, MAX_OPEN_FOLDERS)
    out["care_hidden"] = _id_lists(data.get("care_hidden"), known, MAX_CARE_HIDDEN)
    return out


def _id_lists(data, known, limit) -> dict:
    """{Tresor: [Kennung, …]} ohne Doppelte, leere Einträge und unbekannte Tresore."""
    out = {}
    if not isinstance(data, dict):
        return out
    for vid, ids in data.items():
        if len(out) >= MAX_VAULTS:
            break
        if not (isinstance(vid, str) and isinstance(ids, list)):
            continue
        if known is not None and vid not in known:
            continue
        clean, seen = [], set()
        for i in ids:
            if isinstance(i, str) and i and i not in seen:
                seen.add(i)
                clean.append(i[:1000])
                if len(clean) >= limit:
                    break
        out[vid[:200]] = clean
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


def unmark_trash(home: Path, vid: str, rels) -> dict:
    """Vormerkung „zum Löschen“ für diese Notizen aufheben (nach dem Löschen). Ändert nur ui-state.json."""
    data = load_state(home)
    drop = set(rels)
    marks = data["trash_marks"].get(vid)
    if marks is not None:
        data["trash_marks"][vid] = [r for r in marks if r not in drop]
    return save_state(home, data)
