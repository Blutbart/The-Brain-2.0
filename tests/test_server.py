import http.client
import json
import os
import subprocess
import sys
import tempfile
import threading
import unittest
from pathlib import Path

from tests.helpers import make_vault
from tests.test_store import fts5_available
from thebrain import api, server
from thebrain.server import make_server

PNG = b"\x89PNG\r\n\x1a\n" + b"\x00" * 64
SVG = b'<?xml version="1.0"?>\n<svg xmlns="http://www.w3.org/2000/svg"><circle r="4"/></svg>'


REPO = Path(__file__).resolve().parent.parent
TOKEN = "testtoken-" + "x" * 30


class Client:
    def __init__(self, port, cookie=True):
        self.port = port
        self.cookie = cookie

    def req(self, method, path, body=None, headers=None, host=None, raw=None):
        c = http.client.HTTPConnection("127.0.0.1", self.port, timeout=10)
        h = {"Host": host or f"127.0.0.1:{self.port}"}
        if self.cookie:
            h["Cookie"] = f"tb_{self.port}={TOKEN}"
        if method not in ("GET", "HEAD"):
            h["X-TheBrain"] = "1"
        if body is not None:
            body = json.dumps(body).encode("utf-8")
            h["Content-Type"] = "application/json"
        if raw is not None:
            body = raw
        h.update(headers or {})
        c.request(method, path, body=body, headers=h)
        r = c.getresponse()
        data = r.read()
        c.close()
        return r, data

    def json(self, method, path, body=None):
        r, data = self.req(method, path, body)
        return r.status, json.loads(data.decode("utf-8"))


def wait_for_reindex(timeout: float = 30.0) -> None:
    """Hintergrund-Einlesen abwarten, bevor der Testordner gelöscht wird."""
    for t in threading.enumerate():
        if t.name == server.REINDEX_THREAD:
            t.join(timeout)


@unittest.skipUnless(fts5_available(), "SQLite ohne FTS5")
class ServerTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.addCleanup(wait_for_reindex)
        base = Path(self.tmp.name)
        self.home = base / "home"
        self.root = make_vault(base / "Tresor", {
            "Haus.md": "# Haus\n[[Garten]] ![[bild.png]]", "Garten.md": "# Garten\nHaus <script>x</script>",
            "bild.png": b"\x89PNG-bild",
        })
        (base / "geheim.png").write_bytes(b"geheim")
        self.vid = api.add_vault(self.home, str(self.root), catalog=False)["id"]
        self.start()

    def start(self):
        self.opened = []
        self.revealed = []
        self.server = make_server(self.home, TOKEN, 0, opener=self.opened.append, revealer=self.revealed.append)
        self.port = self.server.server_address[1]
        t = threading.Thread(target=self.server.serve_forever, daemon=True)
        t.start()
        self.addCleanup(self.server.server_close)
        self.addCleanup(self.server.shutdown)
        self.c = Client(self.port)

    def test_requires_token_cookie(self):
        r, data = Client(self.port, cookie=False).req("GET", "/api/vaults")
        self.assertEqual(r.status, 401)
        self.assertIn("Bitte über die App öffnen", data.decode("utf-8"))
        r, _ = Client(self.port, cookie=False).req("GET", "/api/vaults", headers={"Cookie": f"tb_{self.port}=falsch"})
        self.assertEqual(r.status, 401)
        r, _ = Client(self.port, cookie=False).req("GET", "/")
        self.assertEqual(r.status, 401)

    def test_token_query_sets_cookie_and_redirects(self):
        r, _ = Client(self.port, cookie=False).req("GET", f"/?t={TOKEN}")
        self.assertEqual(r.status, 303)
        self.assertEqual(r.getheader("Location"), "/")
        cookie = r.getheader("Set-Cookie")
        self.assertIn(f"tb_{self.port}={TOKEN}", cookie)
        self.assertIn("HttpOnly", cookie)
        self.assertIn("SameSite=Strict", cookie)
        r, _ = Client(self.port, cookie=False).req("GET", "/?t=falsch")
        self.assertEqual(r.status, 401)

    def test_cookie_name_contains_port(self):
        r, _ = Client(self.port, cookie=False).req("GET", f"/?t={TOKEN}")
        cookie = r.getheader("Set-Cookie")
        self.assertTrue(cookie.startswith(f"tb_{self.port}={TOKEN};"), cookie)
        r, _ = Client(self.port, cookie=False).req("GET", "/api/vaults", headers={"Cookie": f"tb_{self.port}={TOKEN}"})
        self.assertEqual(r.status, 200)

    def test_cookie_other_port_rejected(self):
        other = self.port + 1 if self.port < 65535 else self.port - 1
        for cookie in [f"tb_{other}={TOKEN}", f"tb={TOKEN}"]:
            r, _ = Client(self.port, cookie=False).req("GET", "/api/vaults", headers={"Cookie": cookie})
            self.assertEqual(r.status, 401, cookie)

    def test_rejects_foreign_host(self):
        for host in ["evil.example", f"evil.example:{self.port}", "127.0.0.1:1", f"127.0.0.1.evil:{self.port}"]:
            r, _ = self.c.req("GET", "/api/vaults", host=host)
            self.assertEqual(r.status, 403, host)
        r, _ = self.c.req("GET", "/api/vaults", host=f"localhost:{self.port}")
        self.assertEqual(r.status, 200)

    def test_write_needs_header(self):
        r, _ = self.c.req("PUT", "/api/state", body={"active_vault": "x"}, headers={"X-TheBrain": ""})
        self.assertEqual(r.status, 403)
        status, data = self.c.json("PUT", "/api/state", {"active_vault": "x"})
        self.assertEqual((status, data["active_vault"]), (200, "x"))

    def test_csp_and_nosniff_headers(self):
        for path in ["/", "/api/vaults", "/gibtsnicht"]:
            r, _ = self.c.req("GET", path)
            csp = r.getheader("Content-Security-Policy")
            self.assertIn("default-src 'self'", csp, path)
            self.assertIn("script-src 'self'", csp)
            self.assertIn("frame-ancestors 'none'", csp)
            self.assertEqual(r.getheader("X-Content-Type-Options"), "nosniff")
        r, _ = self.c.req("GET", "/api/vaults")
        self.assertEqual(r.getheader("Cache-Control"), "no-store")

    def test_note_and_search_endpoints(self):
        v = f"/api/v/{self.vid}"
        status, n = self.c.json("GET", f"{v}/note?id=Haus")
        self.assertEqual(status, 200)
        self.assertIn('data-note="Garten"', n["html"])
        status, hits = self.c.json("GET", f"{v}/search?q=haus")
        self.assertEqual(status, 200)
        self.assertTrue(any(h["id"] == "Garten" for h in hits))
        status, t = self.c.json("GET", f"{v}/tree")
        self.assertEqual([x["id"] for x in t["notes"]], ["Garten", "Haus"])
        status, h = self.c.json("GET", f"{v}/home")
        self.assertEqual(h["stats"]["notes"], 2)
        status, err = self.c.json("GET", f"{v}/note?id=fehlt")
        self.assertEqual(status, 404)
        self.assertIn("neu einlesen", err["error"])
        status, err = self.c.json("GET", "/api/v/unbekannt/tree")
        self.assertEqual(status, 404)
        status, data = self.c.json("POST", f"{v}/index?force=1")
        self.assertEqual((status, data["skipped"]), (200, False))
        status, vs = self.c.json("GET", "/api/vaults")
        self.assertEqual(vs[0]["id"], self.vid)
        status, upd = self.c.json("PATCH", v, {"name": "Umbenannt"})
        self.assertEqual(upd["name"], "Umbenannt")

    def test_routes_overview_preview_layers(self):
        v = f"/api/v/{self.vid}"
        status, o = self.c.json("GET", f"{v}/overview")
        self.assertEqual(status, 200)
        self.assertEqual([n["id"] for n in o["nodes"]], ["Garten", "Haus"])
        self.assertEqual(len(o["edges"]), 1)
        status, o2 = self.c.json("GET", f"{v}/overview?shape=brain")
        self.assertEqual((status, o2["shape"], len(o2["nodes"])), (200, "brain", 2))
        status, p = self.c.json("GET", f"{v}/preview?id=Garten")
        self.assertEqual((status, p["title"]), (200, "Garten"))
        self.assertEqual(p["excerpt"], "Haus <script>x</script>")
        self.assertEqual([b["id"] for b in p["back"]], ["Haus"])
        status, err = self.c.json("GET", f"{v}/preview?id=fehlt")
        self.assertEqual(status, 404)
        status, lay = self.c.json("GET", f"{v}/layers")
        self.assertEqual((status, lay["base"]["notes"]), (200, 2))
        status, _ = self.c.json("GET", "/api/v/unbekannt/layers")
        self.assertEqual(status, 404)

    def _put_figure(self, data, ctype):
        return self.c.req("PUT", "/api/figure", headers={"Content-Type": ctype}, raw=data)

    def test_figure_upload_png_and_svg(self):
        r, _ = self.c.req("GET", "/api/figure")
        self.assertEqual(r.status, 404)
        r, data = self._put_figure(PNG, "image/png")
        self.assertEqual(r.status, 200, data)
        self.assertTrue((self.home / "figure.png").exists())
        r, data = self.c.req("GET", "/api/figure")
        self.assertEqual((r.status, data, r.getheader("Content-Type")), (200, PNG, "image/png"))
        self.assertEqual(self.c.json("GET", "/api/state")[1]["appearance"]["figure"], "custom")
        r, _ = self._put_figure(SVG, "image/svg+xml")
        self.assertEqual(r.status, 200)
        self.assertFalse((self.home / "figure.png").exists())
        r, data = self.c.req("GET", "/api/figure")
        self.assertEqual((r.status, data, r.getheader("Content-Type")), (200, SVG, "image/svg+xml"))
        self.assertIn("sandbox", r.getheader("Content-Security-Policy"))
        r, _ = self._put_figure(b"  <svg/>", "image/svg+xml")
        self.assertEqual(r.status, 200)

    def test_figure_rejects_big_or_wrong_type(self):
        big = PNG + b"\x00" * (2 * 1024 * 1024)
        r, data = self._put_figure(big, "image/png")
        self.assertEqual(r.status, 413)
        self.assertIn("2 MB", json.loads(data)["error"])
        for data, ctype in [(big, "image/png"), (b"GIF89a....", "image/png"), (PNG, "image/gif"),
                            (PNG, "image/svg+xml"), (b"<html><script>x</script>", "image/svg+xml"),
                            (SVG, "image/png"), (b"", "image/png")]:
            r, _ = self._put_figure(data, ctype)
            self.assertIn(r.status, (400, 413), (data[:10], ctype))
        self.assertFalse((self.home / "figure.png").exists())
        self.assertFalse((self.home / "figure.svg").exists())
        r, _ = self.c.req("PUT", "/api/figure", headers={"Content-Type": "image/png", "X-TheBrain": ""}, raw=PNG)
        self.assertEqual(r.status, 403)

    def test_avatar_upload_and_delete(self):
        jpeg = b"\xff\xd8\xff\xe0" + b"\x00" * 40
        r, _ = self.c.req("GET", "/api/avatar")
        self.assertEqual(r.status, 404)
        self.assertFalse(self.c.json("GET", "/api/state")[1]["profile"]["avatar"])
        for data, ctype, name in ((PNG, "image/png", "avatar.png"), (jpeg, "image/jpeg", "avatar.jpg"),
                                  (SVG, "image/svg+xml", "avatar.svg")):
            r, out = self.c.req("PUT", "/api/avatar", headers={"Content-Type": ctype}, raw=data)
            self.assertEqual(r.status, 200, out)
            self.assertEqual(sorted(p.name for p in self.home.glob("avatar.*")), [name])
            r, got = self.c.req("GET", "/api/avatar")
            self.assertEqual((r.status, got, r.getheader("Content-Type")), (200, data, ctype))
        self.assertTrue(self.c.json("GET", "/api/state")[1]["profile"]["avatar"])
        self.assertFalse((self.home / "figure.svg").exists())  # Figur bleibt unberührt
        # falscher Inhalt oder zu groß
        r, _ = self.c.req("PUT", "/api/avatar", headers={"Content-Type": "image/jpeg"}, raw=PNG)
        self.assertEqual(r.status, 400)
        r, _ = self.c.req("PUT", "/api/avatar", headers={"Content-Type": "image/png"}, raw=PNG + b"\x00" * (2 * 1024 * 1024))
        self.assertEqual(r.status, 413)
        r, _ = self.c.req("PUT", "/api/avatar", headers={"Content-Type": "image/png", "X-TheBrain": ""}, raw=PNG)
        self.assertEqual(r.status, 403)
        status, _ = self.c.json("DELETE", "/api/avatar")
        self.assertEqual(status, 200)
        self.assertEqual(list(self.home.glob("avatar.*")), [])
        self.assertFalse(self.c.json("GET", "/api/state")[1]["profile"]["avatar"])

    def test_figure_delete_resets(self):
        self._put_figure(PNG, "image/png")
        self.c.json("PUT", "/api/state", {"appearance": {"figure": "custom", "theme": "dark"}})
        status, data = self.c.json("DELETE", "/api/figure")
        self.assertEqual(status, 200)
        self.assertFalse((self.home / "figure.png").exists())
        app = self.c.json("GET", "/api/state")[1]["appearance"]
        self.assertEqual((app["figure"], app["theme"]), ("brain", "dark"))
        r, _ = self.c.req("GET", "/api/figure")
        self.assertEqual(r.status, 404)

    def test_open_file_calls_opener_with_checked_path(self):
        status, data = self.c.json("POST", f"/api/v/{self.vid}/open?path=bild.png")
        self.assertEqual((status, data), (200, {"ok": True}))
        self.assertEqual(len(self.opened), 1)
        self.assertEqual(Path(self.opened[0]).resolve(), (self.root / "bild.png").resolve())
        self.assertTrue(Path(self.opened[0]).is_absolute())
        r, _ = self.c.req("GET", f"/api/v/{self.vid}/open?path=bild.png")
        self.assertEqual(r.status, 404)
        r, _ = self.c.req("POST", f"/api/v/{self.vid}/open?path=bild.png", headers={"X-TheBrain": ""})
        self.assertEqual(r.status, 403)
        self.assertEqual(len(self.opened), 1)

    def test_open_file_rejects_traversal(self):
        for bad in ["../geheim.png", "%2e%2e%2fgeheim.png", "/etc/hosts", "Haus.md", "", "fehlt.png"]:
            status, _ = self.c.json("POST", f"/api/v/{self.vid}/open?path={bad}")
            self.assertEqual(status, 404, bad)
        status, _ = self.c.json("POST", "/api/v/unbekannt/open?path=bild.png")
        self.assertEqual(status, 404)
        self.assertEqual(self.opened, [])

    def test_reveal_calls_revealer_with_checked_path(self):
        status, _ = self.c.json("POST", f"/api/v/{self.vid}/reveal?id=Haus")
        self.assertEqual(status, 200)
        self.assertEqual(len(self.revealed), 1)
        self.assertTrue(os.path.isabs(self.revealed[0]))
        self.assertEqual(Path(self.revealed[0]).resolve(), (self.root / "Haus.md").resolve())

    def test_open_in_editor_checked_path(self):
        status, _ = self.c.json("POST", f"/api/v/{self.vid}/edit?id=Haus")
        self.assertEqual(status, 200)
        self.assertEqual(Path(self.opened[-1]).resolve(), (self.root / "Haus.md").resolve())
        self.assertTrue(os.path.isabs(self.opened[-1]))
        n = len(self.opened)
        for bad in ["../geheim", "fehlt", "", "bild.png"]:
            status, _ = self.c.json("POST", f"/api/v/{self.vid}/edit?id={bad}")
            self.assertEqual(status, 404, bad)
        self.assertEqual(len(self.opened), n)

    def test_reveal_rejects_unknown(self):
        for bad in ["../geheim", "fehlt", "", "bild.png"]:
            status, _ = self.c.json("POST", f"/api/v/{self.vid}/reveal?id={bad}")
            self.assertEqual(status, 404, bad)
        r, _ = self.c.req("GET", f"/api/v/{self.vid}/reveal?id=Haus")
        self.assertEqual(r.status, 404)
        self.assertEqual(self.revealed, [])

    def test_backups_api_list_compare_diff(self):
        base = f"/api/v/{self.vid}/backups"
        st, res = self.c.json("GET", base)
        self.assertEqual(st, 200)
        self.assertEqual((res["backups"], res["enabled"], res["keep"]), ([], True, 10))
        st, b = self.c.json("POST", base, {})
        self.assertEqual(st, 200, b)
        self.assertIn("von Hand", b["reason"])
        (self.root / "Haus.md").write_text("# Haus\nneu")
        st, c = self.c.json("GET", f"{base}/{b['id'].replace(' ', '%20')}")
        self.assertEqual(st, 200, c)
        self.assertEqual([x["path"] for x in c["changed"]], ["Haus.md"])
        st, d = self.c.json("GET", f"{base}/{b['id'].replace(' ', '%20')}/diff?path=Haus.md")
        self.assertEqual(st, 200, d)
        self.assertIn(["+", "neu"], d["lines"])
        st, res = self.c.json("GET", base)
        self.assertEqual(len(res["backups"]), 1)
        # Ordner im Finder zeigen: nur der Sicherungsordner in den App-Daten
        st, _ = self.c.json("POST", f"{base}/reveal")
        self.assertEqual(st, 200)
        self.assertTrue(self.revealed[-1].startswith(str(self.home)))

    def test_restore_api_requires_expected(self):
        base = f"/api/v/{self.vid}/backups"
        st, b = self.c.json("POST", base, {})
        bid = b["id"].replace(" ", "%20")
        (self.root / "Haus.md").write_text("anders")
        for body in ({}, {"files": []}, {"files": {}}, {"files": {"Haus.md": 5}}):
            st, res = self.c.json("POST", f"{base}/{bid}/restore", body)
            self.assertEqual(st, 400, body)
        self.assertEqual((self.root / "Haus.md").read_text(), "anders")
        st, c = self.c.json("GET", f"{base}/{bid}")
        fp = c["changed"][0]["fp"]
        st, res = self.c.json("POST", f"{base}/{bid}/restore", {"files": {"Haus.md": fp}})
        self.assertEqual(st, 200, res)
        self.assertEqual(res["results"][0]["status"], "ok")
        self.assertIn("[[Garten]]", (self.root / "Haus.md").read_text())

    def test_diff_path_checked(self):
        base = f"/api/v/{self.vid}/backups"
        st, b = self.c.json("POST", base, {})
        bid = b["id"].replace(" ", "%20")
        for path in ("../geheim.png", "/etc/passwd", "bild.png", "fehlt.md"):
            st, _ = self.c.json("GET", f"{base}/{bid}/diff?path={path}")
            self.assertEqual(st, 404, path)
        st, _ = self.c.json("GET", f"{base}/..%2F..%2Fx")
        self.assertIn(st, (400, 404))

    def test_review_routes(self):
        st, n = self.c.json("GET", f"/api/v/{self.vid}/note?id=Haus")
        st, res = self.c.json("POST", f"/api/v/{self.vid}/review?id=Haus", {"when": "2031-01-02", "fp": n["fp"]})
        self.assertEqual(st, 200, res)
        self.assertTrue((self.root / "Haus.md").read_text().startswith("---\nwiedervorlage: 2031-01-02\n---\n"))
        st, res = self.c.json("POST", f"/api/v/{self.vid}/review?id=Haus", {"when": "morgen", "fp": n["fp"]})
        self.assertEqual(st, 409)
        st, res = self.c.json("GET", f"/api/v/{self.vid}/review")
        self.assertEqual(st, 200)
        self.assertEqual(set(res), {"overdue", "today", "soon", "later", "count"})

    def test_update_route(self):
        calls = []

        def fetch(url):
            calls.append(url)
            return {"tag_name": "v99.0.0", "html_url": "https://github.com/Blutbart/The-Brain-2.0/releases/tag/v99.0.0"}
        self.server.update_fetch = fetch
        st, res = self.c.json("GET", "/api/update")
        self.assertEqual(st, 200)
        self.assertEqual((res["available"], res["version"]), (True, "99.0.0"))
        st, res = self.c.json("PUT", "/api/update", {"skip": "99.0.0"})
        self.assertFalse(res["available"])
        st, res = self.c.json("PUT", "/api/update", {"enabled": "ja"})
        self.assertEqual(st, 400)
        self.assertEqual(len(calls), 1)

    def test_capture_route(self):
        import base64
        status, d = self.c.json("POST", f"/api/v/{self.vid}/capture",
                                {"text": "Schnell notiert", "images": [base64.b64encode(PNG).decode()]})
        self.assertEqual(status, 200)
        self.assertTrue((self.root / d["path"]).is_file())
        self.assertTrue(d["path"].startswith("Posteingang/"))
        big = {"text": "x", "images": ["A" * (3 * 1024 * 1024)]}  # größer als die normale Grenze, aber erlaubt
        status, d = self.c.json("POST", f"/api/v/{self.vid}/capture", big)
        self.assertEqual(status, 400)  # kein gültiges Bild, aber nicht 413

    def test_start_target_only_from_list(self):
        c = Client(self.port, cookie=False)
        r, _ = c.req("GET", f"/?t={TOKEN}&h=erfassen")
        self.assertEqual((r.status, r.getheader("Location")), (303, "/#/erfassen?klein"))
        r, _ = c.req("GET", f"/?t={TOKEN}&h=https://boese.example")
        self.assertEqual(r.getheader("Location"), "/")

    def test_orphans_route(self):
        status, d = self.c.json("GET", f"/api/v/{self.vid}/orphans")
        self.assertEqual(status, 200)
        self.assertEqual(d["orphans"], [{"id": "Haus", "title": "Haus", "out": 1}])  # nur Haus verweist auf Garten

    def test_progress_route(self):
        status, p = self.c.json("GET", f"/api/v/{self.vid}/progress")
        self.assertEqual((status, p), (200, {"running": False, "done": 2, "total": 2, "gen": 1}))
        status, _ = self.c.json("GET", "/api/v/unbekannt/progress")
        self.assertEqual(status, 404)

    def test_file_endpoint_traversal_blocked(self):
        r, data = self.c.req("GET", f"/api/v/{self.vid}/file/bild.png")
        self.assertEqual((r.status, data), (200, b"\x89PNG-bild"))
        self.assertEqual(r.getheader("Content-Type"), "image/png")
        for bad in ["../geheim.png", "%2e%2e%2fgeheim.png", "..%2fgeheim.png", "%2e%2e/geheim.png",
                    "/etc/hosts", "%2Fetc%2Fhosts", "Haus.md"]:
            r, _ = self.c.req("GET", f"/api/v/{self.vid}/file/{bad}")
            self.assertEqual(r.status, 404, bad)

    def test_static_index_served(self):
        r, data = self.c.req("GET", "/")
        self.assertEqual(r.status, 200)
        self.assertIn("text/html", r.getheader("Content-Type"))
        self.assertIn(b"<html", data)
        r, _ = self.c.req("GET", "/static/../server.py")
        self.assertEqual(r.status, 404)
        r, _ = self.c.req("GET", "/static/%2e%2e%2fserver.py")
        self.assertEqual(r.status, 404)

    def test_state_survives_new_server(self):
        self.c.json("PUT", "/api/state", {"active_vault": self.vid, "recent": {self.vid: ["Haus"]}})
        old = self.port
        self.server.shutdown()
        self.server.server_close()
        self.start()
        self.assertNotEqual(self.port, old)
        status, s = self.c.json("GET", "/api/state")
        self.assertEqual((s["active_vault"], s["recent"]), (self.vid, {self.vid: ["Haus"]}))

    def test_bad_json_400(self):
        r, data = self.c.req("PUT", "/api/state", headers={"Content-Type": "application/json"})
        self.assertIn(r.status, (200, 400))
        c = http.client.HTTPConnection("127.0.0.1", self.port, timeout=10)
        c.request("POST", "/api/vaults", body=b"{kaputt", headers={
            "Host": f"127.0.0.1:{self.port}", "Cookie": f"tb_{self.port}={TOKEN}", "X-TheBrain": "1"})
        r = c.getresponse()
        self.assertEqual(r.status, 400)
        self.assertIn("error", json.loads(r.read()))
        c.close()


class ServeProcessTests(unittest.TestCase):
    def test_ready_line_subprocess(self):
        with tempfile.TemporaryDirectory() as t:
            env = dict(os.environ, THEBRAIN_HOME=t, THEBRAIN_TOKEN=TOKEN)
            p = subprocess.Popen([sys.executable, "-m", "thebrain", "serve", "--port", "0"], cwd=REPO, env=env,
                                 stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, encoding="utf-8")
            try:
                line = p.stdout.readline().strip()
                self.assertRegex(line, r"^THEBRAIN_READY port=\d+$")
                port = int(line.split("=")[1])
                r, _ = Client(port).req("GET", "/api/vaults")
                self.assertEqual(r.status, 200)
            finally:
                p.terminate()
                p.wait(timeout=10)
                p.stdout.close()
                p.stderr.close()
            self.assertEqual(p.returncode, 0)
            self.assertTrue((Path(t) / "logs" / "core.log").exists())


    def test_core_ends_when_app_is_gone(self):
        # THEBRAIN_PARENT_PID gehört nicht zum echten Elternprozess: wie nach einem harten Beenden der App
        with tempfile.TemporaryDirectory() as t:
            env = dict(os.environ, THEBRAIN_HOME=t, THEBRAIN_TOKEN=TOKEN, THEBRAIN_PARENT_PID=str(os.getpid() + 999999))
            p = subprocess.Popen([sys.executable, "-m", "thebrain", "serve", "--port", "0"], cwd=REPO, env=env,
                                 stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, encoding="utf-8")
            try:
                self.assertRegex(p.stdout.readline().strip(), r"^THEBRAIN_READY port=\d+$")
                self.assertEqual(p.wait(timeout=30), 0)
            finally:
                if p.poll() is None:
                    p.kill()
                    p.wait()
                p.stdout.close()
                p.stderr.close()


class WatchParentTests(unittest.TestCase):
    def test_stops_when_parent_changes(self):
        seq = iter([4711, 4711, 4711, 1])
        calls = []
        server.watch_parent(4711, lambda: calls.append("stop"), getppid=lambda: next(seq), sleep=lambda s: calls.append(s))
        self.assertEqual(calls, [1.0, 1.0, 1.0, "stop"])

    def test_parent_pid_from_env(self):
        self.assertEqual(server.parent_pid({"THEBRAIN_PARENT_PID": "123"}), 123)
        for bad in ({}, {"THEBRAIN_PARENT_PID": ""}, {"THEBRAIN_PARENT_PID": "abc"}, {"THEBRAIN_PARENT_PID": "1"},
                    {"THEBRAIN_PARENT_PID": "-5"}):
            self.assertIsNone(server.parent_pid(bad))


if __name__ == "__main__":
    unittest.main()


@unittest.skipUnless(fts5_available(), "SQLite ohne FTS5")
class CommentServerTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.addCleanup(wait_for_reindex)
        base = Path(self.tmp.name)
        self.home = base / "home"
        self.root = make_vault(base / "Tresor", {"wiki/Haus.md": "# Haus\nDas Haus hat drei Zimmer.\n"})
        self.vid = api.add_vault(self.home, str(self.root), catalog=False)["id"]
        api.reindex(self.home, self.vid, force=True)
        self.server = make_server(self.home, TOKEN, 0, opener=lambda p: None, revealer=lambda p: None)
        self.port = self.server.server_address[1]
        threading.Thread(target=self.server.serve_forever, daemon=True).start()
        self.addCleanup(self.server.server_close)
        self.addCleanup(self.server.shutdown)
        self.c = Client(self.port)

    def test_comment_endpoints(self):
        note = (self.root / "wiki/Haus.md").read_bytes()
        base = f"/api/v/{self.vid}/comments"
        st, d = self.c.json("GET", base + "?note=wiki/Haus")
        self.assertEqual((st, d["fp"], d["comments"]), (200, "", []))
        st, d = self.c.json("POST", base, {"note": "wiki/Haus", "quote": "drei Zimmer", "line": 2,
                                           "text": "Vier?", "fp": ""})
        self.assertEqual(st, 200)
        kid, fp = d["comment"]["id"], d["fp"]
        self.assertEqual(d["comment"]["line_from"], 2)
        st, d = self.c.json("POST", base, {"note": "wiki/Haus", "text": "Zweiter", "fp": ""})
        self.assertEqual(st, 409)  # Datei gibt es inzwischen
        st, d = self.c.json("PUT", f"{base}/{kid}", {"note": "wiki/Haus", "fp": fp, "status": "erledigt"})
        self.assertEqual((st, d["comments"][0]["status"], d["open"]), (200, "erledigt", 0))
        st, d = self.c.json("PUT", f"{base}/{kid}", {"note": "wiki/Haus", "fp": fp, "text": "x"})
        self.assertEqual(st, 409)  # alter Fingerabdruck
        st, d = self.c.json("PUT", f"{base}/k-zzzz", {"note": "wiki/Haus", "fp": fp})
        self.assertEqual(st, 400)
        st, d = self.c.json("GET", base + "/all?status=alle")
        self.assertEqual((st, d["total"], d["groups"][0]["id"], d["groups"][0]["title"]), (200, 1, "wiki/Haus", "Haus"))
        r, _ = Client(self.port).req("POST", base, {"note": "wiki/Haus", "text": "x", "fp": ""},
                                     headers={"X-TheBrain": "0"})
        self.assertEqual(r.status, 403)
        self.assertEqual((self.root / "wiki/Haus.md").read_bytes(), note)
        # Kommentar-Ordner wird nicht eingelesen
        api.reindex(self.home, self.vid, force=True)
        st, d = self.c.json("GET", f"/api/v/{self.vid}/search?q=Vier")
        self.assertEqual(st, 200)
        self.assertNotIn("Kommentare", json.dumps(d))
