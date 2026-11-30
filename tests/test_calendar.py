import plistlib
import tempfile
import unittest
from datetime import datetime, timedelta
from pathlib import Path

from tests.helpers import make_vault
from thebrain import api, calendar, settings, vaultwrite

ROOT = Path(__file__).resolve().parent.parent
NOW = datetime(2030, 5, 6, 8, 0)  # fest, nie die echte Uhr


class Clock:
    def __init__(self, t=NOW):
        self.t = t

    def __call__(self):
        return self.t


EVENTS = {
    "status": "ok",
    "calendars": [{"id": "cal-a", "title": "Privat", "color": "#ff0000"}, {"id": "cal-b", "title": "Dienst", "color": "bad"}],
    "events": [
        {"id": "e1", "title": "Zahnarzt", "start": "2030-05-06T14:30:00+02:00", "end": "2030-05-06T15:00:00+02:00",
         "allDay": False, "calendar": "cal-a", "location": "Praxis Mitte"},
        {"id": "e2", "title": "Feiertag", "start": "2030-05-06T00:00:00+02:00", "end": "2030-05-07T00:00:00+02:00",
         "allDay": True, "calendar": "cal-b", "location": ""},
        {"id": "e3", "title": "Frühstück", "start": "2030-05-06T07:15:00+02:00", "end": "2030-05-06T08:00:00+02:00",
         "allDay": False, "calendar": "cal-a", "location": ""},
        {"id": "e4", "title": "Zahnarzt Kontrolle", "start": "2030-06-01T09:00:00+02:00",
         "end": "2030-06-01T09:30:00+02:00", "allDay": False, "calendar": "cal-b", "location": ""},
        {"id": "e5", "title": "Zahnarzt alt", "start": "2030-04-20T09:00:00+02:00",
         "end": "2030-04-20T09:30:00+02:00", "allDay": False, "calendar": "cal-a", "location": ""},
        {"title": "kaputt", "start": "gestern"},
    ],
}


class FakeHelper:
    def __init__(self, data=None):
        self.data = data if data is not None else EVENTS
        self.calls = []

    def __call__(self, args):
        self.calls.append(args)
        return self.data


class CalendarTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.home = Path(self.tmp.name) / "home"
        self.home.mkdir()
        calendar.invalidate()
        self.addCleanup(calendar.invalidate)
        self.clock = Clock()

    def turn_on(self, ids=None):
        settings.save(self.home, {"calendar_on": True, **({"calendar_ids": ids} if ids is not None else {})})

    def test_calendar_off_by_default_no_helper_call(self):
        h = FakeHelper()
        self.assertFalse(settings.load(self.home)["calendar_on"])
        self.assertEqual(calendar.day(self.home, "2030-05-06", h, self.clock)["events"], [])
        self.assertEqual(calendar.search(self.home, "Zahnarzt", h, self.clock), {"events": []})
        self.assertEqual(calendar.state(self.home, h, self.clock)["status"], "off")
        self.assertEqual(h.calls, [])
        # ohne Hülle bleibt alles ruhig
        self.turn_on()
        self.assertEqual(calendar.day(self.home, "2030-05-06", None, self.clock)["status"], "unavailable")
        self.assertEqual(calendar.state(self.home, None, self.clock)["status"], "unavailable")

    def test_calendar_denied_status(self):
        self.turn_on()
        h = FakeHelper({"status": "denied", "events": [], "calendars": []})
        res = calendar.day(self.home, "2030-05-06", h, self.clock)
        self.assertEqual((res["status"], res["events"]), ("denied", []))
        self.assertEqual(calendar.search(self.home, "Zahnarzt", h, self.clock), {"events": []})
        calendar.invalidate()
        self.assertEqual(calendar.state(self.home, FakeHelper({"status": "x"}), self.clock)["status"], "denied")

    def test_calendar_day_sorted_allday_first(self):
        self.turn_on()
        h = FakeHelper()
        res = calendar.day(self.home, "2030-05-06", h, self.clock)
        self.assertEqual([e["title"] for e in res["events"]], ["Feiertag", "Frühstück", "Zahnarzt"])
        self.assertEqual(res["events"][2]["color"], "#ff0000")
        self.assertEqual(res["events"][0]["color"], "")  # ungültige Farbe fällt weg
        self.assertEqual(h.calls[0], ["--calendar", "--from", "2030-04-06", "--to", "2030-08-05"])
        self.assertEqual(calendar.day(self.home, "2030-05-07", h, self.clock)["events"], [])  # ganztägig endet 00:00
        # Auswahl der Kalender
        self.turn_on(["cal-b"])
        self.assertEqual([e["title"] for e in calendar.day(self.home, "2030-05-06", h, self.clock)["events"]], ["Feiertag"])
        # außerhalb des Zeitraums: eigener Abruf nur für diesen Tag
        calendar.day(self.home, "2031-01-01", h, self.clock)
        self.assertEqual(h.calls[-1], ["--calendar", "--from", "2031-01-01", "--to", "2031-01-02"])
        self.assertEqual(calendar.as_list(calendar.day(self.home, "2030-05-06", h, self.clock)["events"]),
                         "- ganztägig Feiertag")
        self.turn_on([])
        self.assertEqual(calendar.as_list(calendar.day(self.home, "2030-05-06", h, self.clock)["events"]),
                         "- ganztägig Feiertag\n- 07:15 Frühstück\n- 14:30 Zahnarzt (Praxis Mitte)")
        with self.assertRaises(ValueError):
            calendar.day(self.home, "06.05.2030", h, self.clock)

    def test_calendar_cache_with_fixed_clock(self):
        self.turn_on()
        h = FakeHelper()
        calendar.day(self.home, "2030-05-06", h, self.clock)
        calendar.search(self.home, "Zahn", h, self.clock)
        self.assertEqual(len(h.calls), 1)
        self.clock.t = NOW + timedelta(minutes=14)
        calendar.day(self.home, "2030-05-06", h, self.clock)
        self.assertEqual(len(h.calls), 1)
        self.clock.t = NOW + timedelta(minutes=15)
        calendar.day(self.home, "2030-05-06", h, self.clock)
        self.assertEqual(len(h.calls), 2)
        calendar.invalidate()
        calendar.day(self.home, "2030-05-06", h, self.clock)
        self.assertEqual(len(h.calls), 3)

    def test_calendar_search(self):
        self.turn_on()
        h = FakeHelper()
        self.assertEqual(calendar.search(self.home, "za", h, self.clock), {"events": []})  # unter 3 Zeichen
        titles = [e["title"] for e in calendar.search(self.home, "zahnarzt", h, self.clock)["events"]]
        self.assertEqual(titles, ["Zahnarzt", "Zahnarzt Kontrolle", "Zahnarzt alt"])
        self.assertEqual([e["title"] for e in calendar.search(self.home, "praxis", h, self.clock)["events"]], ["Zahnarzt"])

    def test_calendar_never_written_to_disk(self):
        self.turn_on()
        h = FakeHelper()
        calendar.day(self.home, "2030-05-06", h, self.clock)
        calendar.search(self.home, "Zahnarzt", h, self.clock)
        calendar.state(self.home, h, self.clock, listing=True)
        for p in self.home.rglob("*"):
            if p.is_file():
                text = p.read_bytes()
                self.assertNotIn(b"Zahnarzt", text, p)
                self.assertNotIn(b"Praxis", text, p)

    def test_calendar_settings_validation(self):
        s = settings.save(self.home, {"calendar_ids": ["a", "b"]})
        self.assertEqual(s["calendar_ids"], ["a", "b"])
        for bad in (["a,b"], "a", [1], ["x"] * 51):
            with self.assertRaises(ValueError, msg=bad):
                settings.save(self.home, {"calendar_ids": bad})
        with self.assertRaises(ValueError):
            settings.save(self.home, {"calendar_on": "ja"})


class CalendarApiTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.home = Path(self.tmp.name) / "home"
        self.root = make_vault(Path(self.tmp.name) / "Tresor", {"Posteingang/2030-05-06.md": "# 6. Mai\n\nText\n"})
        self.vid = api.add_vault(self.home, str(self.root), catalog=False)["id"]
        calendar.invalidate()
        self.addCleanup(calendar.invalidate)
        self.helper = FakeHelper()
        self.clock = Clock()

    def test_calendar_append_uses_entry_append(self):
        from thebrain import backup
        settings.save(self.home, {"calendar_on": True})
        f = self.root / "Posteingang/2030-05-06.md"
        fp = vaultwrite.fingerprint(f)
        res = api.calendar_append(self.home, self.vid, "Posteingang/2030-05-06", {"date": "2030-05-06", "expected": fp},
                                  runner=self.helper, clock=self.clock)
        self.assertEqual(f.read_text(encoding="utf-8"), "# 6. Mai\n\nText\n\n- ganztägig Feiertag\n- 07:15 Frühstück\n"
                                                       "- 14:30 Zahnarzt (Praxis Mitte)\n")
        self.assertEqual(len(backup.list_backups(self.home, self.vid)), 1)
        self.assertTrue(res["fp"])
        with self.assertRaises(api.ApiError) as cm:  # alter Fingerabdruck
            api.calendar_append(self.home, self.vid, "Posteingang/2030-05-06", {"date": "2030-05-06", "expected": fp},
                                runner=self.helper, clock=self.clock)
        self.assertEqual(cm.exception.status, 409)
        with self.assertRaises(api.ApiError) as cm:  # Tag ohne Termine
            api.calendar_append(self.home, self.vid, "Posteingang/2030-05-06", {"date": "2030-05-09", "expected": res["fp"]},
                                runner=self.helper, clock=self.clock)
        self.assertEqual(cm.exception.status, 409)

    def test_calendar_api_settings_and_search(self):
        st = api.calendar_settings(self.home, runner=self.helper, clock=self.clock)
        self.assertEqual((st["on"], st["status"], st["calendars"]), (False, "off", []))
        self.assertEqual(self.helper.calls, [])  # aus: keine Anfrage an die Hülle
        self.assertEqual(api.calendar_settings(self.home, runner=None)["status"], "unavailable")
        st = api.calendar_settings_save(self.home, {"on": True, "ids": ["cal-a"]}, runner=self.helper, clock=self.clock)
        self.assertEqual((st["on"], st["ids"], st["status"]), (True, ["cal-a"], "ok"))
        self.assertEqual([c["id"] for c in st["calendars"]], ["cal-a", "cal-b"])
        with self.assertRaises(api.ApiError):
            api.calendar_settings_save(self.home, {"token": "x"}, runner=self.helper)
        res = api.calendar_search(self.home, "Zahnarzt", self.vid, runner=self.helper, clock=self.clock)
        self.assertEqual([(e["title"], e["daily"]) for e in res["events"]],
                         [("Zahnarzt", "Posteingang/2030-05-06"), ("Zahnarzt alt", "")])
        conn = api._calendar_connection(self.home)
        self.assertEqual((conn["name"], conn["ok"]), ("Kalender", False))  # ohne Hülle in den Tests


class MacCalendarFileTests(unittest.TestCase):
    def test_info_plist_has_calendar_text(self):
        with open(ROOT / "mac" / "Info.plist", "rb") as f:
            info = plistlib.load(f)
        self.assertEqual(info["NSCalendarsFullAccessUsageDescription"],
                         "The Brain zeigt deine Termine in der Tagesnotiz und in der Suche. Es ändert nichts im Kalender.")
        swift = (ROOT / "mac" / "Sources" / "main.swift").read_text(encoding="utf-8")
        for part in ("import EventKit", '"--calendar"', "requestFullAccessToEvents", 'case "calendarAccess"'):
            self.assertIn(part, swift)
        self.assertIn("-framework EventKit", (ROOT / "mac" / "build.sh").read_text(encoding="utf-8"))
        self.assertIn("--calendar", (ROOT / "mac" / "smoke.sh").read_text(encoding="utf-8"))


if __name__ == "__main__":
    unittest.main()
