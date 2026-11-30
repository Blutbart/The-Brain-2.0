import json
import socket
import tempfile
import threading
import unittest
import urllib.error
from pathlib import Path

from tests.test_prompt import FakeSecurity
from tests.test_server import Client as HttpClient, TOKEN
from thebrain import api, keychain, paperless

PL_TOKEN = "0123456789abcdef0123456789abcdef01234567"
URL = "http://nas.local:8000"


class FakeResp:
    def __init__(self, data: bytes, headers=None):
        self.data = data
        self.headers = headers or {}

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False

    def read(self, n=-1):
        return self.data if n is None or n < 0 else self.data[:n]


def doc(i, title="Rechnung", **kw):
    d = {"id": i, "title": title, "created": "2030-01-02", "correspondent": 1, "document_type": 2, "tags": [3, 4],
         "content": "Viel Text " * 10, "archive_serial_number": 17, "added": "2030-01-03T10:00:00Z",
         "original_file_name": "scan.pdf", "mime_type": "application/pdf", "archived_file_name": "a.pdf"}
    d.update(kw)
    return d


class FakePaperless:
    """Ersetzt urlopen für Paperless: feste Antworten je Pfad, merkt sich die Anfragen."""
    def __init__(self):
        self.requests = []
        self.fail = None          # None | "timeout" | "refused" | 401 | 500
        self.docs = [doc(1), doc(2, "Vertrag")]

    def __call__(self, req, timeout=None):
        self.requests.append((req, timeout))
        if self.fail == "timeout":
            raise socket.timeout("timed out")
        if self.fail == "refused":
            raise urllib.error.URLError(ConnectionRefusedError(61, "Connection refused " + PL_TOKEN))
        if isinstance(self.fail, int):
            raise urllib.error.HTTPError(req.full_url, self.fail, "x", {}, None)
        path = req.full_url.split("://", 1)[1].split("/", 1)[1].split("?")[0]
        q = dict(x.split("=", 1) for x in req.full_url.split("?", 1)[1].split("&")) if "?" in req.full_url else {}
        path = "/" + path
        names = {"/api/correspondents/": [{"id": 1, "name": "Stadtwerke"}],
                 "/api/document_types/": [{"id": 2, "name": "Rechnung"}],
                 "/api/tags/": [{"id": 3, "name": "Strom"}, {"id": 4, "name": "2030"}]}
        if path in names:
            return self.json({"count": len(names[path]), "next": None, "results": names[path]})
        if path == "/api/documents/":
            if q.get("is_in_inbox") == "true":
                return self.json({"count": 3, "next": None, "results": self.docs[:1]})
            if "more_like_id" in q:
                return self.json({"count": 1, "next": None, "results": self.docs[1:]})
            results = [dict(d, __search_hit__={"highlights": "Die <span class=\"match\">Rechnung</span> &amp; mehr"})
                       for d in self.docs] if "query" in q else self.docs
            return self.json({"count": len(results), "next": None, "results": results[:int(q.get("page_size", 25))]},
                             {"X-Version": "3.3.0", "X-Api-Version": "10"})
        if path == "/api/documents/1/":
            return self.json(dict(self.docs[0], notes=[{"note": "Bezahlt", "created": "2030-01-05T08:00:00Z",
                                                        "user": {"username": "sven"}}]))
        if path == "/api/documents/1/preview/":
            return FakeResp(b"%PDF-1.7 Vorschau", {"Content-Type": "application/pdf"})
        raise urllib.error.HTTPError(req.full_url, 404, "x", {}, None)

    @staticmethod
    def json(obj, headers=None):
        return FakeResp(json.dumps(obj).encode(), headers)


class Clock:
    def __init__(self):
        self.t = 1000.0

    def __call__(self):
        return self.t


class KeychainTests(unittest.TestCase):
    def test_keychain_two_services(self):
        calls = []
        store = {}

        def runner(args, inp=None):
            calls.append((args, inp))
            if args[1] == "-i":
                svc = inp.split('-s "')[1].split('"')[0]
                store[svc] = inp.split(" -w ")[1].strip()
                return 0, ""
            svc = args[args.index("-s") + 1]
            if "find-generic-password" in args:
                return (0, store[svc] + "\n") if svc in store else (44, "")
            store.pop(svc, None)
            return 0, ""
        keychain.set_key("sk-ant-" + "a" * 30, runner)                      # bisheriger Aufruf: Claude
        keychain.set_key(PL_TOKEN, runner, service="paperless")
        self.assertEqual(set(store), {"The Brain 2.0 – Claude API", "The Brain 2.0 – Paperless"})
        self.assertEqual(keychain.get_key(runner, service="paperless"), PL_TOKEN)
        self.assertEqual(keychain.get_key(runner), "sk-ant-" + "a" * 30)
        keychain.delete_key(runner, service="paperless")
        self.assertFalse(keychain.has_key(runner, service="paperless"))
        self.assertTrue(keychain.has_key(runner))
        for args, inp in calls:  # Token nie in der Befehlszeile
            self.assertNotIn(PL_TOKEN, " ".join(args))
        for bad in ("kurz", "a" * 201, PL_TOKEN + " -s x", "abc-def-ghi-jkl-mno-pqr"):
            with self.assertRaises(ValueError):
                keychain.set_key(bad, runner, service="paperless")
        with self.assertRaises(ValueError):
            keychain.has_key(runner, service="unbekannt")


class UrlTests(unittest.TestCase):
    def test_check_url_http_only_private(self):
        public = lambda h: ["93.184.216.34"]
        private = lambda h: ["192.168.178.20"]
        ok = {"http://nas.local:8000/": "http://nas.local:8000", "http://192.168.1.5:8000": "http://192.168.1.5:8000",
              "http://10.0.0.2": "http://10.0.0.2", "http://172.20.1.1:80/paperless/": "http://172.20.1.1:80/paperless",
              "http://localhost:8000/api/": "http://localhost:8000", "https://paperless.example.org": "https://paperless.example.org",
              "http://nas.home.arpa:8000": "http://nas.home.arpa:8000", "nas.local:8000": "http://nas.local:8000"}
        for url, want in ok.items():
            self.assertEqual(paperless.check_url(url, public), want, url)
        # Name, der nur auf eine private Adresse zeigt, gilt als Heimnetz
        self.assertEqual(paperless.check_url("http://nas:8000", private), "http://nas:8000")
        for bad in ("http://paperless.example.org", "http://8.8.8.8:8000", "http://172.32.0.1", "ftp://nas.local",
                    "http://user:pass@nas.local", "http://nas.local/?token=x", "paperless.example.org", "", "http://"):
            with self.assertRaises(ValueError, msg=bad):
                paperless.check_url(bad, public)
        with self.assertRaises(ValueError):
            paperless.check_url("http://nas", lambda h: [])  # nicht auflösbar

    def test_paperless_off_by_default(self):
        with tempfile.TemporaryDirectory() as d:
            self.assertEqual(paperless.load_settings(d), {"enabled": False, "url": ""})
            fake = FakePaperless()
            with self.assertRaises(api.ApiError) as e:
                api.paperless_check(d, FakeSecurity(), fake)
            self.assertEqual(e.exception.status, 409)
            self.assertEqual(fake.requests, [])  # kein Netzverkehr, solange aus
            with self.assertRaises(ValueError):
                paperless.save_settings(d, {"enabled": True})  # ohne Adresse nicht einschaltbar
            s = paperless.save_settings(d, {"url": URL, "enabled": True})
            self.assertEqual(s, {"enabled": True, "url": URL})
            self.assertEqual(oct((Path(d) / "paperless.json").stat().st_mode & 0o777), "0o600")
            self.assertNotIn("token", (Path(d) / "paperless.json").read_text())


class ClientTests(unittest.TestCase):
    def setUp(self):
        paperless.clear_cache()
        self.fake = FakePaperless()
        self.clock = Clock()
        self.c = paperless.Client(URL, PL_TOKEN, self.fake, self.clock)

    def test_client_headers(self):
        info = self.c.info()
        self.assertEqual(info, {"count": 2, "version": "3.3.0", "api_version": "10"})
        req, timeout = self.fake.requests[0]
        self.assertEqual(req.get_method(), "GET")
        self.assertEqual(timeout, 5)
        self.assertTrue(req.full_url.startswith(URL + "/api/documents/?"))
        # Token nur als nicht weitergeleitete Kopfzeile (geht bei einer Weiterleitung nicht mit)
        self.assertEqual(req.unredirected_hdrs.get("Authorization"), "Token " + PL_TOKEN)
        self.assertNotIn("Authorization", req.headers)
        self.assertNotIn(PL_TOKEN, req.full_url)
        self.assertNotIn(PL_TOKEN, repr(self.c))
        # nur lesen: jede Anfrage ist GET
        self.c.search("Rechnung")
        self.c.document(1)
        self.c.inbox_count()
        self.c.similar(1)
        self.c.preview(1)
        self.assertEqual({r.get_method() for r, _ in self.fake.requests}, {"GET"})

    def test_search_mapped(self):
        r = self.c.search("Rechnung")
        search = [t for r, t in self.fake.requests if "query=" in r.full_url]
        self.assertEqual(search, [3])  # Suche: 3 s
        self.assertEqual(r["count"], 2)
        hit = r["results"][0]
        self.assertEqual(hit, {"id": 1, "title": "Rechnung", "created": "2030-01-02", "correspondent": "Stadtwerke",
                               "document_type": "Rechnung", "tags": ["Strom", "2030"], "snippet": "Die Rechnung & mehr"})

    def test_document_and_notes(self):
        d = self.c.document(1)
        self.assertEqual(d["asn"], 17)
        self.assertEqual(d["link"], URL + "/documents/1/details")
        self.assertEqual(d["notes"], [{"note": "Bezahlt", "created": "2030-01-05", "user": "sven"}])
        self.assertTrue(d["archived"])
        with self.assertRaises(paperless.NotFound):
            self.c.document(99)

    def test_client_timeout_silent(self):
        for fail, cls in (("timeout", paperless.Unreachable), ("refused", paperless.Unreachable),
                          (401, paperless.Denied), (500, paperless.PaperlessError)):
            self.fake.fail = fail
            with self.assertRaises(cls) as e:
                self.c.info()
            self.assertNotIn(PL_TOKEN, str(e.exception))
            self.assertLess(len(str(e.exception)), 300)

    def test_names_cached_with_fixed_clock(self):
        self.c.search("a")
        name_calls = lambda: len([r for r, _ in self.fake.requests if "/api/tags/" in r.full_url])
        self.assertEqual(name_calls(), 1)
        self.clock.t += 299
        self.c.search("b")
        self.assertEqual(name_calls(), 1)
        self.clock.t += 2
        self.c.search("c")
        self.assertEqual(name_calls(), 2)

    def test_preview_size_limit(self):
        data, ctype = self.c.preview(1)
        self.assertEqual((data, ctype), (b"%PDF-1.7 Vorschau", "application/pdf"))
        with self.assertRaises(paperless.TooLarge):
            self.c.preview(1, limit=5)


class PaperlessApiTests(unittest.TestCase):
    def setUp(self):
        paperless.clear_cache()
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.home = Path(self.tmp.name) / "home"
        self.sec = FakeSecurity()
        self.fake = FakePaperless()

    def enable(self):
        api.paperless_settings_save(self.home, {"url": URL, "enabled": True}, self.sec)
        api.paperless_token_set(self.home, {"token": PL_TOKEN}, self.sec)

    def test_token_never_in_response_or_error(self):
        from thebrain.server import make_server
        server = make_server(self.home, TOKEN, 0, runner=self.sec, paperless_fetch=self.fake,
                             resolve=lambda h: ["93.184.216.34"])
        threading.Thread(target=server.serve_forever, daemon=True).start()
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        c = HttpClient(server.server_address[1])
        st, res = c.json("PUT", "/api/paperless/settings", {"url": "http://paperless.example.org", "enabled": True})
        self.assertEqual(st, 400)  # http ins Internet abgelehnt
        st, res = c.json("PUT", "/api/paperless/settings", {"url": URL + "/", "enabled": True})
        self.assertEqual((st, res["url"], res["http"], res["token"]), (200, URL, True, False))
        st, res = c.json("POST", "/api/paperless/check", {})
        self.assertEqual(st, 409)  # noch kein Token
        st, res = c.json("PUT", "/api/paperless/token", {"token": PL_TOKEN})
        self.assertEqual((st, res["token"]), (200, True))
        self.assertNotIn(PL_TOKEN, json.dumps(res))
        st, res = c.json("POST", "/api/paperless/check", {})
        self.assertEqual((st, res["version"], res["count"]), (200, "3.3.0", 2))
        self.fake.fail = "refused"
        st, res = c.json("POST", "/api/paperless/check", {})
        self.assertEqual(st, 502)
        self.assertNotIn(PL_TOKEN, json.dumps(res))
        st, res = c.json("GET", "/api/paperless/settings")
        self.assertNotIn(PL_TOKEN, json.dumps(res))
        st, res = c.json("DELETE", "/api/paperless/token")
        self.assertEqual((st, res["token"]), (200, False))
        # nichts mit dem Token in den App-Daten
        for p in self.home.rglob("*"):
            if p.is_file():
                self.assertNotIn(PL_TOKEN.encode(), p.read_bytes(), p)
            self.assertNotIn(PL_TOKEN, p.name)

    def test_connection_overview(self):
        con = api._paperless_connection(self.home, self.sec, self.fake)
        self.assertIsNone(con["ok"])
        self.assertIn("Aus", con["status"])
        self.enable()
        api._pl_mark("")
        con = api._paperless_connection(self.home, self.sec, self.fake)
        self.assertIn("geprüft", con["status"])  # blockiert nicht, prüft im Hintergrund
        api.paperless_check(self.home, self.sec, self.fake)
        self.assertTrue(api._paperless_connection(self.home, self.sec, self.fake)["ok"])
        self.fake.fail = "timeout"
        with self.assertRaises(api.ApiError):
            api.paperless_check(self.home, self.sec, self.fake)
        con = api._paperless_connection(self.home, self.sec, self.fake)
        self.assertFalse(con["ok"])
        self.assertIn("Nicht erreichbar", con["status"])


class PaperlessSearchTests(unittest.TestCase):
    def setUp(self):
        from tests.helpers import make_vault
        paperless.clear_cache()
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        base = Path(self.tmp.name)
        self.home = base / "home"
        self.root = make_vault(base / "T", {"Rechnung.md": "# Rechnung\nStrom bezahlt\n"})
        self.vid = api.add_vault(self.home, str(self.root))["id"]
        self.sec = FakeSecurity()
        self.fake = FakePaperless()
        api.paperless_settings_save(self.home, {"url": URL, "enabled": True}, self.sec)
        api.paperless_token_set(self.home, {"token": PL_TOKEN}, self.sec)

    def test_paperless_search_mapped(self):
        r = api.paperless_search(self.home, "Rechnung", 1, "5", self.sec, self.fake)
        self.assertEqual(r["count"], 2)
        self.assertEqual(r["results"][0]["correspondent"], "Stadtwerke")
        req = [x for x, _ in self.fake.requests if "query=" in x.full_url][0]
        self.assertIn("page_size=5", req.full_url)
        r = api.paperless_search(self.home, "Rechnung", "2", None, self.sec, self.fake)
        req = [x for x, _ in self.fake.requests if "query=" in x.full_url][-1]
        self.assertIn("page_size=25", req.full_url)
        self.assertIn("page=2", req.full_url)

    def test_paperless_search_short_query(self):
        r = api.paperless_search(self.home, " ab ", 1, None, self.sec, self.fake)
        self.assertEqual(r, {"count": 0, "results": [], "more": False, "short": True})
        self.assertEqual(self.fake.requests, [])

    def test_search_notes_unaffected_when_unreachable(self):
        self.fake.fail = "timeout"
        with self.assertRaises(api.ApiError) as e:
            api.paperless_search(self.home, "Rechnung", 1, "5", self.sec, self.fake)
        self.assertEqual(e.exception.status, 502)
        hits = api.search_view(self.home, self.vid, "Rechnung")
        self.assertEqual([h["id"] for h in hits], ["Rechnung"])

    def test_inbox_count(self):
        self.assertEqual(api.paperless_inbox_count(self.home, self.sec, self.fake), {"enabled": True, "count": 3})
        inbox = api.paperless_inbox(self.home, 1, self.sec, self.fake)
        self.assertEqual([d["id"] for d in inbox["results"]], [1])
        api.paperless_settings_save(self.home, {"enabled": False}, self.sec)
        n = len(self.fake.requests)
        self.assertEqual(api.paperless_inbox_count(self.home, self.sec, self.fake), {"enabled": False, "count": 0})
        self.assertEqual(len(self.fake.requests), n)  # aus: keine Anfrage


class PaperlessDocTests(unittest.TestCase):
    def setUp(self):
        paperless.clear_cache()
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.home = Path(self.tmp.name) / "home"
        self.sec = FakeSecurity()
        self.fake = FakePaperless()
        api.paperless_settings_save(self.home, {"url": URL, "enabled": True}, self.sec)
        api.paperless_token_set(self.home, {"token": PL_TOKEN}, self.sec)

    def test_doc_view_fields(self):
        d = api.paperless_doc(self.home, "1", self.sec, self.fake)
        for k in ("title", "created", "correspondent", "document_type", "tags", "asn", "notes", "content", "link"):
            self.assertIn(k, d)
        self.assertNotIn(PL_TOKEN, json.dumps(d))
        for bad in ("abc", "0", "-1", "1/../2"):
            with self.assertRaises(api.ApiError) as e:
                api.paperless_doc(self.home, bad, self.sec, self.fake)
            self.assertEqual(e.exception.status, 404)

    def test_copy_link_format(self):
        self.fake.docs[0] = doc(1, "Rechnung [Januar]\n2030")
        paperless.clear_cache()
        d = api.paperless_doc(self.home, 1, self.sec, self.fake)
        self.assertEqual(d["copy_link"], "[Rechnung  Januar  2030](http://nas.local:8000/documents/1/details)")

    def test_similar(self):
        r = api.paperless_similar(self.home, 1, self.sec, self.fake)
        self.assertEqual([x["id"] for x in r["results"]], [2])
        req = [x for x, _ in self.fake.requests if "more_like_id" in x.full_url][0]
        self.assertIn("more_like_id=1", req.full_url)
        self.assertIn("page_size=5", req.full_url)

    def test_preview_route_headers(self):
        from thebrain.server import make_server
        server = make_server(self.home, TOKEN, 0, runner=self.sec, paperless_fetch=self.fake)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        c = HttpClient(server.server_address[1])
        r, body = c.req("GET", "/api/paperless/doc/1/preview")
        self.assertEqual((r.status, body), (200, b"%PDF-1.7 Vorschau"))
        self.assertEqual(r.getheader("Content-Type"), "application/pdf")
        self.assertIn("frame-ancestors 'self'", r.getheader("Content-Security-Policy"))
        r, _ = c.req("GET", "/api/paperless/doc/99/preview")
        self.assertEqual(r.status, 404)

    def test_open_cache_limit(self):
        opened = []
        big = b"%PDF" + b"x" * 1000
        self.fake.docs[0] = doc(1, "A/../B: Rechnung")
        orig = self.fake.__call__

        def fetch(req, timeout=None):
            if req.full_url.endswith("/preview/"):
                self.fake.requests.append((req, timeout))
                return FakeResp(big, {"Content-Type": "application/pdf"})
            return orig(req, timeout)
        for i in range(3):
            api.paperless_open(self.home, 1, opened.append, self.sec, fetch, limit=2500)
            d = self.home / "paperless-vorschau"
            # andere Dateien im Zwischenspeicher (ältere Dokumente) nachbilden
            (d / f"paperless-{100 + i} alt.pdf").write_bytes(b"y" * 1000)
        d = self.home / "paperless-vorschau"
        self.assertEqual(oct(d.stat().st_mode & 0o777), "0o700")
        files = sorted(p.name for p in d.iterdir())
        total = sum(p.stat().st_size for p in d.iterdir())
        self.assertLessEqual(total, 2500 + 1000)  # nach dem letzten Öffnen kam noch eine Datei dazu
        p = Path(opened[-1])
        self.assertEqual(p.parent, d.absolute())
        self.assertTrue(p.name.startswith("paperless-1 "))
        self.assertTrue(p.name.endswith(".pdf"))
        self.assertNotIn("/", p.name[len("paperless-1 "):])
        self.assertEqual(oct(p.stat().st_mode & 0o777), "0o600")
        self.assertIn(p.name, files)
        self.assertNotIn(PL_TOKEN, "".join(files))


if __name__ == "__main__":
    unittest.main()
