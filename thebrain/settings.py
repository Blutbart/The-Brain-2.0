"""Globale Einstellungen der App (für alle Tresore) in app_home/settings.json.

Enthält nur Einstellungen, nie Zugangsdaten: Pfad zu Claude Code, KI für Einträge, Übergabe-Art,
Rechte-Stufe, Höchstdauer der Hintergrund-Läufe, Mitteilung bei Ende, Uhrzeit voranstellen.
Ungültige Werte werden zum Standard.
"""
import json
import os
import tempfile
from pathlib import Path

ENGINES = ("claude_code", "api")
MODES = ("terminal", "background")
LEVELS = ("lesen", "bearbeiten", "befehle")
RUN_MINUTES = (5, 120)
PATH_MAX = 1024

DEFAULTS = {
    "claude_path": "",        # leer = automatisch suchen
    "claude_found": "",       # zuletzt gefundener Pfad (gemerkt, V1)
    "entry_engine": "claude_code",
    "handoff_mode": "terminal",
    "handoff_level": "bearbeiten",
    "run_minutes": 30,
    "notify": True,
    "entry_time": None,       # None = automatisch (an bei Tagesnotizen), sonst gemerkte Wahl
    "calendar_on": False,     # Stufe 7 (K9): Kalender lesen, Standard aus
    "calendar_ids": [],       # ausgewählte Kalender (nur Kennungen); leer = alle
}
CAL_IDS_MAX = 50


def _file(home) -> Path:
    return Path(home) / "settings.json"


def _path(v) -> str:
    if not isinstance(v, str) or len(v) > PATH_MAX or "\x00" in v or "\n" in v:
        return ""
    v = v.strip()
    return v if (v == "" or v.startswith("/") or v.startswith("~/")) else ""


def clean(data) -> dict:
    data = data if isinstance(data, dict) else {}
    out = dict(DEFAULTS)
    out["claude_path"] = _path(data.get("claude_path", ""))
    out["claude_found"] = _path(data.get("claude_found", ""))
    if data.get("entry_engine") in ENGINES:
        out["entry_engine"] = data["entry_engine"]
    if data.get("handoff_mode") in MODES:
        out["handoff_mode"] = data["handoff_mode"]
    if data.get("handoff_level") in LEVELS:
        out["handoff_level"] = data["handoff_level"]
    m = data.get("run_minutes")
    if isinstance(m, int) and not isinstance(m, bool) and RUN_MINUTES[0] <= m <= RUN_MINUTES[1]:
        out["run_minutes"] = m
    if isinstance(data.get("notify"), bool):
        out["notify"] = data["notify"]
    if isinstance(data.get("entry_time"), bool):
        out["entry_time"] = data["entry_time"]
    if isinstance(data.get("calendar_on"), bool):
        out["calendar_on"] = data["calendar_on"]
    out["calendar_ids"] = _cal_ids(data.get("calendar_ids"))
    return out


def _cal_ids(v) -> list:
    if not isinstance(v, list):
        return []
    ids = [x for x in v if isinstance(x, str) and 0 < len(x) <= 200 and x.isprintable() and "," not in x]
    return list(dict.fromkeys(ids))[:CAL_IDS_MAX]


def load(home) -> dict:
    try:
        return clean(json.loads(_file(home).read_text(encoding="utf-8")))
    except (OSError, ValueError):
        return clean(None)


def check(changes) -> dict:
    """Prüft Änderungen aus der Oberfläche streng (ValueError bei ungültigen Werten)."""
    if not isinstance(changes, dict):
        raise ValueError("Ungültige Anfrage.")
    out = {}
    for k, v in changes.items():
        if k == "claude_path":
            p = _path(v)
            if p == "" and isinstance(v, str) and v.strip():
                raise ValueError("Pfad zu Claude Code: bitte einen absoluten Pfad angeben (beginnt mit /).")
            out[k] = p
        elif k == "entry_engine" and v in ENGINES:
            out[k] = v
        elif k == "handoff_mode" and v in MODES:
            out[k] = v
        elif k == "handoff_level" and v in LEVELS:
            out[k] = v
        elif k == "run_minutes":
            if not (isinstance(v, int) and not isinstance(v, bool) and RUN_MINUTES[0] <= v <= RUN_MINUTES[1]):
                raise ValueError(f"Höchstdauer: {RUN_MINUTES[0]} bis {RUN_MINUTES[1]} Minuten.")
            out[k] = v
        elif k in ("notify",) and isinstance(v, bool):
            out[k] = v
        elif k == "entry_time" and (v is None or isinstance(v, bool)):
            out[k] = v
        elif k == "calendar_on" and isinstance(v, bool):
            out[k] = v
        elif k == "calendar_ids":
            if not isinstance(v, list) or len(v) > CAL_IDS_MAX or _cal_ids(v) != list(dict.fromkeys(v)):
                raise ValueError("Ungültige Kalenderauswahl.")
            out[k] = _cal_ids(v)
        else:
            raise ValueError(f"Ungültige Einstellung „{str(k)[:40]}“.")
    return out


def save(home, changes: dict, trusted: bool = False) -> dict:
    """Übernimmt Änderungen und speichert. trusted=True für Werte aus dem Kern (z. B. gefundener Pfad)."""
    data = load(home)
    data.update(changes if trusted else check(changes))
    data = clean(data)
    home = Path(home)
    home.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=home, prefix=".settings-", suffix=".tmp")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False, indent=1, sort_keys=True)
        os.replace(tmp, _file(home))
    except BaseException:
        if os.path.exists(tmp):
            os.unlink(tmp)
        raise
    return data
