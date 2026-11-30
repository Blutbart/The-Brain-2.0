"""Wiedervorlage: Notizen mit einem Datum im Kopf (Feld einstellbar, Standard „wiedervorlage“).

Gesetzt wird nur per Knopf: die App ändert genau diese eine Kopfzeile (vaultwrite.set_header_field),
vorher sichert sie die Notiz (backup.create_single). „Heute“ kommt immer von außen (Uhr), nie aus der Datei.
"""
import calendar
import posixpath
import sqlite3
from datetime import date, timedelta

from . import backup
from . import vaultwrite as vw
from .note import parse_review
from .store import _connect

SOON_DAYS = 14


def resolve(when, today: date):
    """morgen, woche, monat, entfernen (None) oder ein Datum JJJJ-MM-TT → Datum als Text."""
    if when == "entfernen":
        return None
    if when == "morgen":
        return (today + timedelta(days=1)).isoformat()
    if when == "woche":
        return (today + timedelta(days=7)).isoformat()
    if when == "monat":
        y, m = (today.year + 1, 1) if today.month == 12 else (today.year, today.month + 1)
        return date(y, m, min(today.day, calendar.monthrange(y, m)[1])).isoformat()
    if isinstance(when, str):
        r = parse_review(when)
        if r:
            return r
    raise ValueError("Ungültiges Datum für die Wiedervorlage.")


def due(db_path, today: date) -> dict:
    """Überfällig, heute, demnächst (bis SOON_DAYS Tage), später. count = überfällig + heute."""
    out = {"overdue": [], "today": [], "soon": [], "later": [], "count": 0}
    con = _connect(db_path)
    if con is None:
        return out
    try:
        rows = con.execute("SELECT id, title, review FROM notes WHERE review != '' ORDER BY review, id").fetchall()
    except sqlite3.Error:
        rows = []
    finally:
        con.close()
    t = today.isoformat()
    last = (today + timedelta(days=SOON_DAYS)).isoformat()
    for nid, title, r in rows:
        item = {"id": nid, "title": title, "review": r, "folder": posixpath.dirname(nid)}
        if r < t:
            out["overdue"].append(item)
        elif r == t:
            out["today"].append(item)
        elif r <= last:
            out["soon"].append(item)
        else:
            out["later"].append(item)
    out["count"] = len(out["overdue"]) + len(out["today"])
    return out


def set_review(home, vault_id: str, root, rel: str, field: str, when, expected: str, clock) -> dict:
    """Setzt oder entfernt die Wiedervorlage einer Notiz. Vorher Einzelsicherung."""
    value = resolve(when, clock().date())
    backup.create_single(home, vault_id, root, rel, "vor Wiedervorlage", clock)
    fp = vw.set_header_field(root, rel, field, value, expected)
    return {"review": value or "", "fp": fp}
