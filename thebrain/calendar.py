"""Kalender nur lesen (Stufe 7, K9, V26–V30).

Die Termine liest die Mac-Hülle über EventKit im Modus „--calendar --from JJJJ-MM-TT --to JJJJ-MM-TT
[--calendars id,id]“ (Pfad wie bei PDF-Text über THEBRAIN_PDF_HELPER). Ohne Hülle (Tests, Linux), ohne Erlaubnis
oder ausgeschaltet gibt es einfach keine Termine.

Die Termine liegen nur im Speicher des Kerns, nie auf der Platte, und werden nach 15 Minuten neu gelesen (oder
wenn das Fenster nach vorn kommt). Teilnehmer und Notizen der Termine liest die Hülle gar nicht erst.
"""
import json
import os
import re
import subprocess
import threading
from datetime import date, timedelta

from . import settings

TTL = timedelta(minutes=15)
TIMEOUT = 20
BACK_DAYS = 30
AHEAD_DAYS = 90
SEARCH_MIN = 3
SEARCH_MAX = 5
EVENTS_MAX = 2000
TEXT_MAX = 300
STATUSES = ("ok", "denied", "notDetermined")
_DATE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
_TIME = re.compile(r"^\d{4}-\d{2}-\d{2}T(\d{2}):(\d{2})")


class CalendarError(Exception):
    pass


def default_runner(env=None):
    """Runner über die Hülle (args → dict) oder None, wenn es keine gibt."""
    env = os.environ if env is None else env
    helper = env.get("THEBRAIN_PDF_HELPER", "")
    if not helper or not os.path.isabs(helper) or not os.access(helper, os.X_OK):
        return None
    return lambda args: run_helper([helper], args)


def run_helper(cmd: list, args: list) -> dict:
    try:
        r = subprocess.run([*cmd, *args], capture_output=True, timeout=TIMEOUT, stdin=subprocess.DEVNULL)
    except subprocess.TimeoutExpired:
        raise CalendarError("Zeitlimit beim Lesen des Kalenders") from None
    except OSError as e:
        raise CalendarError(f"Hilfsprogramm nicht startbar: {e.strerror or e}") from None
    try:
        data = json.loads(r.stdout.decode("utf-8", errors="replace") or "null")
    except ValueError:
        raise CalendarError("Antwort des Hilfsprogramms unlesbar") from None
    if not isinstance(data, dict) or r.returncode != 0 or "error" in data:
        raise CalendarError(str((data or {}).get("error") if isinstance(data, dict) else "") or "Lesen fehlgeschlagen")
    return data


def helper_args(frm: date, to: date, ids) -> list:
    args = ["--calendar", "--from", frm.isoformat(), "--to", to.isoformat()]
    if ids:
        args += ["--calendars", ",".join(ids)]
    return args


def _text(v) -> str:
    return " ".join(str(v or "").split())[:TEXT_MAX]


def _clean(data: dict) -> dict:
    """Nur bekannte Felder mit geprüften Werten."""
    status = data.get("status") if data.get("status") in STATUSES else "denied"
    cals = []
    for c in data.get("calendars") or []:
        if isinstance(c, dict) and isinstance(c.get("id"), str) and c["id"]:
            color = c.get("color") if isinstance(c.get("color"), str) and re.match(r"^#[0-9a-fA-F]{6}$", c.get("color") or "") else ""
            cals.append({"id": c["id"][:200], "title": _text(c.get("title")) or "Kalender", "color": color})
    colors = {c["id"]: c["color"] for c in cals}
    events = []
    for e in (data.get("events") or [])[:EVENTS_MAX]:
        if not isinstance(e, dict) or not isinstance(e.get("start"), str) or not _TIME.match(e["start"]):
            continue
        end = e.get("end") if isinstance(e.get("end"), str) and _TIME.match(e.get("end") or "") else e["start"]
        cal = e.get("calendar") if isinstance(e.get("calendar"), str) else ""
        events.append({"id": _text(e.get("id"))[:200], "title": _text(e.get("title")) or "(ohne Titel)",
                       "start": e["start"][:30], "end": end[:30], "allDay": e.get("allDay") is True,
                       "calendar": cal[:200], "color": colors.get(cal, ""), "location": _text(e.get("location"))})
    return {"status": status, "events": events, "calendars": cals}


class Cache:
    """Termine im Speicher je Zeitraum, mit Uhr von außen (nie auf der Platte)."""

    def __init__(self):
        self.lock = threading.Lock()
        self.items = {}

    def get(self, key, now):
        with self.lock:
            hit = self.items.get(key)
            if hit and now - hit[0] < TTL:
                return hit[1]
        return None

    def put(self, key, now, data):
        with self.lock:
            if len(self.items) > 20:
                self.items.clear()
            self.items[key] = (now, data)

    def clear(self):
        with self.lock:
            self.items.clear()


_cache = Cache()
def invalidate():
    _cache.clear()


def config(home) -> dict:
    s = settings.load(home)
    return {"on": s["calendar_on"], "ids": list(s["calendar_ids"])}


def fetch(home, frm: date, to: date, runner, clock, ids=None) -> dict:
    """Termine im Zeitraum [frm, to) aus dem Speicher oder von der Hülle."""
    now = clock()
    key = (frm.isoformat(), to.isoformat(), tuple(ids or ()))
    hit = _cache.get(key, now)
    if hit is not None:
        return hit
    data = _clean(runner(helper_args(frm, to, ids)))
    _cache.put(key, now, data)
    return data


def _window(clock) -> tuple:
    today = clock().date()
    return today - timedelta(days=BACK_DAYS), today + timedelta(days=AHEAD_DAYS + 1)


def state(home, runner, clock, listing: bool = False) -> dict:
    """Stand für Einstellungen und Anbindungen: off | unavailable | ok | denied | notDetermined | error."""
    c = config(home)
    out = {"on": c["on"], "ids": c["ids"], "shell": runner is not None, "calendars": []}
    if runner is None:
        return dict(out, status="unavailable")
    if not c["on"] and not listing:
        return dict(out, status="off")
    frm, to = _window(clock)
    try:
        data = fetch(home, frm, to, runner, clock)  # alle Kalender, damit die Liste vollständig ist
    except CalendarError as e:
        return dict(out, status="error", error=str(e))
    return dict(out, status=data["status"] if c["on"] or listing else "off", calendars=data["calendars"])


def _sort_key(e: dict):
    return (0 if e["allDay"] else 1, e["start"], e["title"].casefold())


def _selected(events: list, ids: list) -> list:
    return [e for e in events if not ids or e["calendar"] in ids]


def day(home, day_iso: str, runner, clock) -> dict:
    """Termine eines Tages, ganztägige zuerst, dann nach Beginn."""
    if not isinstance(day_iso, str) or not _DATE.match(day_iso):
        raise ValueError("Ungültiges Datum.")
    d = date.fromisoformat(day_iso)
    c = config(home)
    out = {"on": c["on"], "date": day_iso, "events": [], "status": "off"}
    if not c["on"]:
        return out
    if runner is None:
        return dict(out, status="unavailable")
    frm, to = _window(clock)
    if not frm <= d < to:
        frm, to = d, d + timedelta(days=1)
    data = fetch(home, frm, to, runner, clock)
    if data["status"] != "ok":
        return dict(out, status=data["status"])
    events = [e for e in _selected(data["events"], c["ids"]) if _covers(e, d)]
    return dict(out, status="ok", events=sorted(events, key=_sort_key))


def _covers(e: dict, d: date) -> bool:
    """Liegt der Termin (auch mehrtägig) an diesem Tag?"""
    start = date.fromisoformat(e["start"][:10])
    end = date.fromisoformat(e["end"][:10])
    if e["allDay"] and end > start and e["end"][11:16] == "00:00":
        end -= timedelta(days=1)  # ganztägig bis Mitternacht des Folgetags
    return start <= d <= max(start, end)


def search(home, q: str, runner, clock) -> dict:
    """Termine im Zeitraum 30 Tage zurück bis 90 Tage voraus, deren Titel oder Ort q enthält (höchstens 5)."""
    c = config(home)
    q = " ".join(str(q or "").split()).casefold()
    if not c["on"] or runner is None or len(q) < SEARCH_MIN:
        return {"events": []}
    frm, to = _window(clock)
    try:
        data = fetch(home, frm, to, runner, clock)
    except CalendarError:
        return {"events": []}
    if data["status"] != "ok":
        return {"events": []}
    today = clock().date().isoformat()
    hits = [e for e in _selected(data["events"], c["ids"])
            if q in e["title"].casefold() or q in e["location"].casefold()]
    # kommende zuerst (aufsteigend), dann vergangene (neueste zuerst)
    coming = sorted((e for e in hits if e["start"][:10] >= today), key=lambda e: e["start"])
    past = sorted((e for e in hits if e["start"][:10] < today), key=lambda e: e["start"], reverse=True)
    return {"events": (coming + past)[:SEARCH_MAX]}


def as_list(events: list) -> str:
    """„Als Liste einfügen“ (V28): - HH:MM Titel (Ort); ganztägige ohne Uhrzeit."""
    out = []
    for e in sorted(events, key=_sort_key):
        m = _TIME.match(e["start"])
        when = "ganztägig" if e["allDay"] or not m else f"{m.group(1)}:{m.group(2)}"
        out.append(f"- {when} {e['title']}" + (f" ({e['location']})" if e["location"] else ""))
    return "\n".join(out)
