"""Lokaler Webserver: liefert Oberfläche und API, nur auf 127.0.0.1 und nur mit dem Start-Token."""
import hmac
import json
import logging
import os
import re
import secrets
import shutil
import signal
import subprocess
import sys
import threading
import traceback
from http.cookies import SimpleCookie
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, unquote, urlsplit

from . import api, runs, settings, state, watch
from .config import load_registry

WEB_DIR = Path(__file__).resolve().parent / "web"
CSP = ("default-src 'self'; img-src 'self' data:; style-src 'self'; script-src 'self'; "
       "frame-ancestors 'none'")
SVG_CSP = "default-src 'none'; style-src 'unsafe-inline'; sandbox"
PREVIEW_CSP = "default-src 'none'; frame-ancestors 'self'"  # Paperless-Vorschau: nur in der eigenen Seite
STATIC_TYPES = {".html": "text/html; charset=utf-8", ".css": "text/css; charset=utf-8",
                ".js": "text/javascript; charset=utf-8", ".svg": "image/svg+xml", ".png": "image/png"}
MAX_BODY = 1024 * 1024
PROMPT_BODY = 4 * 1024 * 1024  # Prompt bis 300.000 Zeichen, als JSON
START_TARGETS = {"erfassen": "/#/erfassen?klein"}
REINDEX_THREAD = "thebrain-reindex"  # Name des Hintergrund-Einlesens (Tests warten darauf)

log = logging.getLogger("thebrain")


class _Server(ThreadingHTTPServer):
    daemon_threads = True
    allow_reuse_address = False

    def __init__(self, addr, handler, home: Path, token: str, opener, revealer, runner=None, urlopen=None,
                 update_fetch=None, paperless_fetch=None, resolve=None):
        super().__init__(addr, handler)
        self.paperless_fetch = paperless_fetch  # für Tests: ersetzt Paperless
        self.resolve = resolve                  # für Tests: ersetzt die Namensauflösung (Heimnetz-Prüfung)
        self.update_fetch = update_fetch  # für Tests: ersetzt die Abfrage bei GitHub
        self.runner = runner      # für Tests: ersetzt /usr/bin/security und open
        self.urlopen = urlopen    # für Tests: ersetzt den Netzaufruf
        self.home = Path(home)
        self.token = token
        self.opener = opener
        self.revealer = revealer


class Handler(BaseHTTPRequestHandler):
    server_version = "TheBrain"
    sys_version = ""
    protocol_version = "HTTP/1.1"

    # --- Ausgabe ---------------------------------------------------------------
    def log_message(self, fmt, *args):
        log.info("%s %s", self.command, urlsplit(self.path).path[:200])

    def _headers(self, status: int, ctype: str, length: int, extra=None, csp: str = CSP):
        self.send_response(status)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(length))
        self.send_header("Content-Security-Policy", csp)
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Referrer-Policy", "no-referrer")
        for k, v in (extra or {}).items():
            self.send_header(k, v)
        self.end_headers()

    def _send(self, status: int, body: bytes, ctype: str, extra=None):
        self._headers(status, ctype, len(body), extra)
        if self.command != "HEAD":
            self.wfile.write(body)

    def _json(self, status: int, data):
        body = json.dumps(data, ensure_ascii=False).encode("utf-8")
        self._send(status, body, "application/json; charset=utf-8", {"Cache-Control": "no-store"})

    def _error(self, status: int, message: str):
        self._json(status, {"error": message})

    # --- Schutz ----------------------------------------------------------------
    def _host_ok(self) -> bool:
        port = self.server.server_address[1]
        return self.headers.get("Host", "") in (f"127.0.0.1:{port}", f"localhost:{port}")

    def _cookie_name(self) -> str:
        # Port im Namen: mehrere Kerne (z. B. nach Neustart) überschreiben sich nicht gegenseitig
        return f"tb_{self.server.server_address[1]}"

    def _cookie_ok(self) -> bool:
        raw = self.headers.get("Cookie", "")
        try:
            c = SimpleCookie(raw)
        except Exception:
            return False
        tb = c.get(self._cookie_name())
        return tb is not None and hmac.compare_digest(tb.value.encode(), self.server.token.encode())

    def _guard(self, write: bool) -> bool:
        if not self._host_ok():
            self._error(403, "Zugriff verweigert.")
            return False
        if not self._cookie_ok():
            self._send(401, "Bitte über die App öffnen.".encode("utf-8"), "text/plain; charset=utf-8",
                       {"Cache-Control": "no-store"})
            return False
        if write and self.headers.get("X-TheBrain") != "1":
            self._error(403, "Zugriff verweigert.")
            return False
        return True

    def _read_raw(self) -> None:
        """Liest den Rumpf immer vollständig, damit die Verbindung danach sauber weiterläuft."""
        self._raw, self._raw_error = b"", None
        try:
            n = int(self.headers.get("Content-Length") or 0)
        except ValueError:
            self._raw_error = api.ApiError(400, "Ungültige Anfrage.")
            self.close_connection = True
            return
        path = urlsplit(self.path).path
        limit = (api.FIGURE_MAX if path in ("/api/figure", "/api/avatar") else
                 api.CAPTURE_MAX_BODY if path.endswith("/capture") or path.endswith("/plan/image") else
                 PROMPT_BODY if (path.endswith("/plan/handoff") or path == "/api/claude/sharpen"
                                 or path.endswith("/reply")) else MAX_BODY)
        if n > limit:
            self._raw_error = api.ApiError(413, "Anfrage zu groß.")
            self.close_connection = True
            if n <= 4 * limit:  # mäßig zu groß: verwerfen, damit der Absender die Meldung sauber bekommt
                left = n
                while left > 0:
                    chunk = self.rfile.read(min(left, 65536))
                    if not chunk:
                        break
                    left -= len(chunk)
            return
        if n > 0:
            self._raw = self.rfile.read(n)

    def _body(self):
        if self._raw_error:
            raise self._raw_error
        raw = self._raw
        if not raw:
            return {}
        try:
            return json.loads(raw.decode("utf-8"))
        except (ValueError, UnicodeDecodeError):
            raise api.ApiError(400, "Ungültige Anfrage (kein JSON).") from None

    # --- Verteilung ------------------------------------------------------------
    def do_GET(self):
        self._dispatch(write=False)

    def do_HEAD(self):
        self._dispatch(write=False)

    def do_POST(self):
        self._dispatch(write=True)

    def do_PUT(self):
        self._dispatch(write=True)

    def do_PATCH(self):
        self._dispatch(write=True)

    def do_DELETE(self):
        self._dispatch(write=True)

    def _dispatch(self, write: bool):
        try:
            self._read_raw()
            url = urlsplit(self.path)
            query = parse_qs(url.query)
            if self.command == "GET" and url.path == "/" and "t" in query:
                if not self._host_ok():
                    return self._error(403, "Zugriff verweigert.")
                if not hmac.compare_digest(query["t"][0].encode(), self.server.token.encode()):
                    return self._send(401, "Bitte über die App öffnen.".encode("utf-8"), "text/plain; charset=utf-8")
                # Ziel nach der Anmeldung nur aus einer festen Liste (z. B. kleines Erfassen-Fenster der Hülle)
                target = START_TARGETS.get(query.get("h", [""])[0], "/")
                return self._send(303, b"", "text/plain", {
                    "Location": target, "Cache-Control": "no-store",
                    "Set-Cookie": f"{self._cookie_name()}={self.server.token}; HttpOnly; SameSite=Strict; Path=/"})
            if not self._guard(write):
                return
            self._route(url.path, query)
        except api.ApiError as e:
            self._error(e.status, e.message)
        except (BrokenPipeError, ConnectionResetError):
            pass
        except Exception:
            log.error("Fehler bei %s %s\n%s", self.command, urlsplit(self.path).path[:200], traceback.format_exc())
            try:
                self._error(500, "Interner Fehler. Einzelheiten stehen im Protokoll.")
            except OSError:
                pass

    def _route(self, path: str, query: dict):
        home = self.server.home
        m = self.command
        q = lambda k, d="": query.get(k, [d])[0]
        if m in ("GET", "HEAD") and (path == "/" or path.startswith("/static/")):
            return self._static("index.html" if path == "/" else unquote(path[len("/static/"):]))
        if path == "/api/state":
            if m == "GET":
                return self._json(200, state.load_state(home))
            if m == "PUT":
                return self._json(200, state.save_state(home, self._body()))
        if path in ("/api/figure", "/api/avatar"):
            fig = path == "/api/figure"
            if m in ("GET", "HEAD"):
                return self._image(*(api.figure_file(home) if fig else api.avatar_file(home)))
            if m == "PUT":
                if self._raw_error:
                    if self._raw_error.status == 413:
                        raise api.ApiError(413, "Das Bild ist größer als 2 MB.")
                    raise self._raw_error
                save = api.save_figure if fig else api.save_avatar
                return self._json(200, save(home, self.headers.get("Content-Type", ""), self._raw))
            if m == "DELETE":
                return self._json(200, api.delete_figure(home) if fig else api.delete_avatar(home))
        if path == "/api/prompt":
            if m == "GET":
                return self._json(200, api.prompt_settings(home, self.server.runner))
            if m == "PUT":
                return self._json(200, api.prompt_settings_save(home, self._body(), self.server.runner))
        if path == "/api/update":
            if m == "GET":
                return self._json(200, api.update_view(home, self.server.update_fetch))
            if m == "PUT":
                return self._json(200, api.update_settings(home, self._body(), self.server.update_fetch))
        if path == "/api/claude/key":
            if m == "PUT":
                return self._json(200, api.claude_key_set(home, self._body(), self.server.runner))
            if m == "DELETE":
                return self._json(200, api.claude_key_delete(home, self.server.runner))
        if path == "/api/claude-code":
            if m == "GET":
                return self._json(200, api.claude_code_view(home, self.server.runner))
            if m == "PUT":
                return self._json(200, api.claude_code_save(home, self._body(), self.server.runner))
        if path == "/api/claude-code/check" and m == "POST":
            return self._json(200, api.claude_code_view(home, self.server.runner, check=True))
        if path == "/api/entry/cancel" and m == "POST":
            return self._json(200, api.entry_cancel(home, self._body()))
        if path == "/api/paperless/settings":
            if m == "GET":
                return self._json(200, api.paperless_settings(home, self.server.runner))
            if m == "PUT":
                return self._json(200, api.paperless_settings_save(home, self._body(), self.server.runner,
                                                                   self.server.resolve))
        if path == "/api/paperless/token":
            if m == "PUT":
                return self._json(200, api.paperless_token_set(home, self._body(), self.server.runner))
            if m == "DELETE":
                return self._json(200, api.paperless_token_delete(home, self.server.runner))
        if path == "/api/paperless/search" and m == "GET":
            return self._json(200, api.paperless_search(home, q("q"), q("page", "1"), q("limit"), self.server.runner,
                                                        self.server.paperless_fetch))
        if path == "/api/paperless/inbox" and m == "GET":
            return self._json(200, api.paperless_inbox(home, q("page", "1"), self.server.runner,
                                                       self.server.paperless_fetch))
        if path == "/api/paperless/inbox/count" and m == "GET":
            return self._json(200, api.paperless_inbox_count(home, self.server.runner, self.server.paperless_fetch))
        if path.startswith("/api/paperless/doc/"):
            did, _, action = path[len("/api/paperless/doc/"):].partition("/")
            fetch = self.server.paperless_fetch
            if not action and m == "GET":
                return self._json(200, api.paperless_doc(home, did, self.server.runner, fetch))
            if action == "similar" and m == "GET":
                return self._json(200, api.paperless_similar(home, did, self.server.runner, fetch))
            if action == "preview" and m in ("GET", "HEAD"):
                data, ctype = api.paperless_preview(home, did, self.server.runner, fetch)
                self._headers(200, ctype, len(data), {"Cache-Control": "no-store", "Content-Disposition": "inline"},
                              csp=PREVIEW_CSP)
                if m != "HEAD":
                    self.wfile.write(data)
                return None
            if action == "open" and m == "POST":
                return self._json(200, api.paperless_open(home, did, self.server.opener, self.server.runner, fetch))
        if path == "/api/paperless/check" and m == "POST":
            return self._json(200, api.paperless_check(home, self.server.runner, self.server.paperless_fetch))
        if path == "/api/runs" and m == "GET":
            return self._json(200, api.runs_list(home))
        if path == "/api/runs/active" and m == "GET":
            return self._json(200, api.runs_active(home))
        if path.startswith("/api/runs/"):
            rid, _, action = path[len("/api/runs/"):].partition("/")
            rid = unquote(rid)
            if not action and m == "GET":
                return self._json(200, api.run_status(home, rid, q("since", "0")))
            if action == "cancel" and m == "POST":
                return self._json(200, api.run_cancel(home, rid))
            if action == "reply" and m == "POST":
                return self._json(200, api.run_reply(home, rid, self._body(), self.server.runner))
            if action == "terminal" and m == "POST":
                return self._json(200, api.run_terminal(home, rid, self._handoff_runner()))
            if action == "comments-done" and m == "POST":
                return self._json(200, api.run_comments_done(home, rid))
        if path == "/api/calendar/settings":
            if m == "GET":
                return self._json(200, api.calendar_settings(home))
            if m == "PUT":
                return self._json(200, api.calendar_settings_save(home, self._body()))
        if path == "/api/calendar/refresh" and m == "POST":
            return self._json(200, api.calendar_refresh(home))
        if path == "/api/calendar/day" and m == "GET":
            return self._json(200, api.calendar_day(home, q("date")))
        if path == "/api/calendar/search" and m == "GET":
            return self._json(200, api.calendar_search(home, q("q"), q("vault")))
        if path == "/api/checks/active" and m == "GET":
            return self._json(200, api.checks_active(home))
        if path.startswith("/api/checks/"):
            cid, _, action = path[len("/api/checks/"):].partition("/")
            cid = unquote(cid)
            if not action and m == "GET":
                return self._json(200, api.check_view(home, cid))
            if action == "cancel" and m == "POST":
                return self._json(200, api.check_cancel(home, cid))
            fm = re.match(r"^finding/(\d{1,4})/(comment|ignore)$", action)
            if fm and m == "POST":
                if fm.group(2) == "comment":
                    res = api.check_finding_comment(home, cid, fm.group(1))
                    return self._json(200, res)
                return self._json(200, api.check_finding_ignore(home, cid, fm.group(1)))
        if path == "/api/claude/sharpen" and m == "POST":
            return self._json(200, api.claude_sharpen(home, self._body(), self.server.runner, self.server.urlopen))
        if path == "/api/setup/templates" and m == "GET":
            return self._json(200, api.setup_templates())
        if path == "/api/setup/preview" and m == "POST":
            return self._json(200, api.setup_preview(home, self._body()))
        if path == "/api/setup/apply" and m == "POST":
            return self._json(200, api.setup_apply(home, self._body()))
        if path == "/api/vaults":
            if m == "GET":
                return self._json(200, api.list_vaults(home))
            if m == "POST":
                b = self._body()
                if not isinstance(b, dict):
                    raise api.ApiError(400, "Ungültige Anfrage.")
                return self._json(200, api.add_vault(home, b.get("path"), b.get("name"), b.get("catalog", True)))
        if path.startswith("/api/v/"):
            rest = path[len("/api/v/"):]
            vid_raw, _, sub = rest.partition("/")
            vid = unquote(vid_raw)
            if sub == "":
                if m == "PATCH":
                    return self._json(200, api.update_vault(home, vid, self._body()))
                if m == "DELETE":
                    api.remove_vault(home, vid)
                    return self._json(200, {"ok": True})
            elif sub == "index" and m == "POST":
                return self._json(200, api.reindex(home, vid, force=q("force") == "1"))
            elif sub == "open" and m == "POST":
                return self._open(vid, q("path"))
            elif sub == "plans" and m == "POST":
                return self._json(200, api.plan_create(home, vid, self._body()))
            elif sub == "plan" and m == "PUT":
                return self._json(200, api.plan_save(home, vid, q("id"), self._body()))
            elif sub == "plan/prompt" and m == "POST":
                return self._json(200, api.plan_prompt(home, vid, q("id"), self._body()))
            elif sub == "plan/handoff" and m == "POST":
                return self._json(200, api.plan_handoff(home, vid, q("id"), self._body(), self._handoff_runner()))
            elif sub == "plan/project/preview" and m == "POST":
                return self._json(200, api.project_preview(home, vid, q("id"), self._body()))
            elif sub == "plan/project" and m == "POST":
                res = api.project_create(home, vid, q("id"), self._body())
                self._reindex_later(vid)
                return self._json(200, res)
            elif sub == "plan/image" and m == "PUT":
                if self._raw_error:
                    raise self._raw_error
                return self._json(200, api.plan_add_image(home, vid, q("id"), self._raw))
            elif sub == "capture" and m == "POST":
                res = api.capture_note(home, vid, self._body())
                self._reindex_later(vid)
                return self._json(200, res)
            elif sub == "entry/propose" and m == "POST":
                return self._json(200, api.entry_propose(home, vid, q("id"), self._body(), self.server.runner,
                                                         self.server.urlopen))
            elif sub == "entry/accept" and m == "POST":
                res = api.entry_accept(home, vid, q("id"), self._body())
                self._reindex_later(vid)
                return self._json(200, res)
            elif sub == "entry/append" and m == "POST":
                res = api.entry_append(home, vid, q("id"), self._body())
                self._reindex_later(vid)
                return self._json(200, res)
            elif sub == "reveal" and m == "POST":
                return self._reveal(vid, q("id"))
            elif sub == "daily" and m == "POST":
                return self._json(200, api.daily_note(home, vid))
            elif sub == "edit" and m == "POST":
                return self._open_note(vid, q("id"))
            elif sub == "revise/propose" and m == "POST":
                return self._json(200, api.revise_propose(home, vid, self._body(), self.server.runner,
                                                          self.server.urlopen))
            elif sub == "revise/accept" and m == "POST":
                return self._json(200, api.revise_accept(home, vid, self._body()))
            elif sub == "revise/cancel" and m == "POST":
                return self._json(200, api.entry_cancel(home, self._body()))
            elif sub == "revise/handoff" and m == "POST":
                return self._json(200, api.revise_handoff(home, vid, self._body(), self.server.runner))
            elif sub == "calendar/append" and m == "POST":
                res = api.calendar_append(home, vid, q("id"), self._body())
                return self._json(200, res)
            elif sub == "areas" and m == "GET":
                return self._json(200, api.areas_list(home, vid))
            elif sub == "areas/preview" and m == "POST":
                return self._json(200, api.area_preview(home, vid, self._body()))
            elif sub == "areas/apply" and m == "POST":
                return self._json(200, api.area_apply(home, vid, self._body()))
            elif sub == "setup-prompt" and m == "POST":
                return self._json(200, api.setup_prompt_preview(home, vid, self._body()))
            elif sub == "setup-prompt/last" and m == "GET":
                return self._json(200, api.setup_prompt_last(home, vid))
            elif sub == "setup-prompt/remember" and m == "POST":
                return self._json(200, api.setup_prompt_remember(home, vid, self._body()))
            elif sub == "setup-prompt/handoff" and m == "POST":
                return self._json(200, api.setup_prompt_handoff(home, vid, self._body(), self.server.runner))
            elif sub == "trash/preview" and m == "POST":
                return self._json(200, api.trash_preview(home, vid, self._body()))
            elif sub == "trash/remove" and m == "POST":
                return self._json(200, api.trash_remove(home, vid, self._body()))
            elif sub == "trash/undo" and m == "POST":
                return self._json(200, api.trash_undo(home, vid, self._body()))
            elif sub == "check" and m == "GET":
                return self._json(200, api.check_overview(home, vid))
            elif sub == "check/estimate" and m == "POST":
                return self._json(200, api.check_estimate(home, vid, self._body()))
            elif sub == "check/start" and m == "POST":
                return self._json(200, api.check_start(home, vid, self._body(), self.server.runner,
                                                       self.server.urlopen))
            elif sub == "check/ignored" and m == "GET":
                return self._json(200, api.check_ignored(home, vid))
            elif sub == "check/ignored" and m == "DELETE":
                return self._json(200, api.check_unignore(home, vid, q("key")))
            elif sub == "undo" and m == "POST":
                return self._json(200, api.undo(home, vid, self._body()))
            elif sub == "comments" and m == "POST":
                return self._json(200, api.comment_add(home, vid, self._body()))
            elif sub == "comments/orphan" and m == "POST":
                return self._json(200, api.comments_orphan_dismiss(home, vid, self._body()))
            elif sub.startswith("comments/k-") and m == "PUT":
                return self._json(200, api.comment_update(home, vid, sub[len("comments/"):], self._body()))
            elif sub == "task/open" and m == "POST":
                return self._json(200, api.task_open(home, vid, self._body()))
            elif sub == "task/done" and m == "POST":
                return self._json(200, api.task_done(home, vid, self._body()))
            elif sub == "review" and m == "POST":
                res = api.review_set(home, vid, q("id"), self._body())
                self._reindex_later(vid)
                return self._json(200, res)
            elif sub == "backups" and m == "POST":
                return self._json(200, api.backup_now(home, vid, self._body()))
            elif sub == "backups/reveal" and m == "POST":
                return self._reveal_path(api.backups_folder(home, vid))
            elif sub.startswith("backups/") and sub.endswith("/restore") and m == "POST":
                bid = unquote(sub[len("backups/"):-len("/restore")])
                res = api.backup_restore(home, vid, bid, self._body())
                self._reindex_later(vid)
                return self._json(200, res)
            elif m in ("GET", "HEAD"):
                if sub == "home":
                    return self._json(200, api.home_view(home, vid))
                if sub == "overview":
                    return self._json(200, api.overview_view(home, vid, q("shape", "ring")))
                if sub == "preview":
                    return self._json(200, api.preview_view(home, vid, q("id")))
                if sub == "layers":
                    return self._json(200, api.layers_view(home, vid, self.server.runner))
                if sub == "plans":
                    return self._json(200, api.plans_view(home, vid))
                if sub == "plan":
                    return self._json(200, api.plan_view(home, vid, q("id")))
                if sub == "plan/image":
                    p, ctype = api.plan_image(home, vid, q("id"), q("name"))
                    return self._send(200, p.read_bytes(), ctype, {"Cache-Control": "no-cache"})
                if sub == "orphans":
                    return self._json(200, api.orphans_view(home, vid))
                if sub == "progress":
                    return self._json(200, api.progress_view(home, vid))
                if sub == "tree":
                    return self._json(200, api.tree_view(home, vid))
                if sub == "search":
                    return self._json(200, api.search_view(home, vid, q("q")))
                if sub == "note":
                    return self._json(200, api.note_view(home, vid, q("id")))
                if sub == "backups":
                    return self._json(200, api.backups_view(home, vid))
                if sub == "review":
                    return self._json(200, api.review_view(home, vid))
                if sub == "comments":
                    return self._json(200, api.comments_view(home, vid, q("note")))
                if sub == "comments/all":
                    return self._json(200, api.comments_all(home, vid, q("status")))
                if sub == "care":
                    return self._json(200, api.care_view(home, vid))
                if sub == "satellites":
                    return self._json(200, api.satellites_view(home, vid))
                if sub == "growth":
                    return self._json(200, api.growth_view(home, vid))
                if sub == "intake":
                    return self._json(200, api.intake_view(home, vid, q("note"), q("folder")))
                if sub == "care/conflicts":
                    return self._json(200, api.care_conflicts(home, vid))
                if sub == "tasks":
                    return self._json(200, api.tasks_view(home, vid, done=q("done") == "1"))
                if sub == "suggest-target":
                    return self._json(200, api.suggest_target(home, vid, q("note")))
                if sub == "peek":
                    return self._json(200, api.peek_view(home, vid, q("id")))
                if sub == "recent":
                    return self._json(200, api.recent_view(home, vid, q("days", "7")))
                if sub.startswith("backups/") and sub.endswith("/diff"):
                    return self._json(200, api.backup_diff(home, vid, unquote(sub[len("backups/"):-len("/diff")]),
                                                           q("path")))
                if sub.startswith("backups/") and "/" not in sub[len("backups/"):]:
                    return self._json(200, api.backup_view(home, vid, unquote(sub[len("backups/"):])))
                if sub.startswith("file/"):
                    return self._file(vid, unquote(sub[len("file/"):]))
        raise api.ApiError(404, "Nicht gefunden.")

    def _handoff_runner(self):
        r = self.server.runner
        if r is None:
            return None

        def run(args):
            code, _ = r(args, None)
            if code != 0:
                from . import prompt
                raise prompt.HandoffError("Das Terminal konnte nicht geöffnet werden.")
        return run

    def _reindex_later(self, vid: str):
        """Nach dem Schreiben gleich neu einlesen (im Hintergrund), damit die Notiz sofort auftaucht."""
        home = self.server.home

        def run():
            try:
                api.reindex(home, vid, force=True)
            except Exception:
                log.error("Einlesen nach dem Schreiben fehlgeschlagen\n%s", traceback.format_exc())
        threading.Thread(target=run, daemon=True, name=REINDEX_THREAD).start()

    def _static(self, name: str):
        allowed = {p.name for p in WEB_DIR.iterdir() if p.is_file()} if WEB_DIR.is_dir() else set()
        if name not in allowed:
            raise api.ApiError(404, "Nicht gefunden.")
        p = WEB_DIR / name
        ctype = STATIC_TYPES.get(p.suffix.lower(), "application/octet-stream")
        self._send(200, p.read_bytes(), ctype, {"Cache-Control": "no-cache"})

    def _image(self, p, ctype):
        data = p.read_bytes()
        csp = SVG_CSP if ctype == "image/svg+xml" else CSP
        self._headers(200, ctype, len(data), {"Cache-Control": "no-cache"}, csp=csp)
        if self.command != "HEAD":
            self.wfile.write(data)

    def _open(self, vid: str, rel: str):
        # Nur Anhänge aus der Anhang-Tabelle, mit denselben Prüfungen wie beim Ausliefern
        p, _ = api.resolve_file(self.server.home, vid, rel)
        try:
            self.server.opener(str(Path(p).absolute()))
        except (OSError, subprocess.SubprocessError) as e:
            log.error("Öffnen fehlgeschlagen: %s", e)
            raise api.ApiError(500, "Die Datei konnte nicht geöffnet werden.") from None
        return self._json(200, {"ok": True})

    def _reveal(self, vid: str, note_id: str):
        p = api.note_file(self.server.home, vid, note_id)
        try:
            self.server.revealer(str(Path(p).absolute()))
        except (OSError, subprocess.SubprocessError) as e:
            log.error("Im Finder zeigen fehlgeschlagen: %s", e)
            raise api.ApiError(500, "Der Finder konnte die Datei nicht zeigen.") from None
        return self._json(200, {"ok": True})

    def _open_note(self, vid: str, note_id: str):
        """K8: Notiz im Standardprogramm für Markdown öffnen. Pfad geprüft wie bei „Im Finder zeigen“."""
        p = api.note_file(self.server.home, vid, note_id)
        try:
            self.server.opener(str(Path(p).absolute()))
        except (OSError, subprocess.SubprocessError) as e:
            log.error("Im Editor öffnen fehlgeschlagen: %s", e)
            raise api.ApiError(500, "Die Notiz konnte nicht geöffnet werden.") from None
        return self._json(200, {"ok": True})

    def _reveal_path(self, p: Path):
        try:
            self.server.revealer(str(Path(p).absolute()))
        except (OSError, subprocess.SubprocessError) as e:
            log.error("Im Finder zeigen fehlgeschlagen: %s", e)
            raise api.ApiError(500, "Der Finder konnte den Ordner nicht zeigen.") from None
        return self._json(200, {"ok": True})

    def _file(self, vid: str, rel: str):
        p, ctype = api.resolve_file(self.server.home, vid, rel)
        size = p.stat().st_size
        csp = SVG_CSP if ctype == "image/svg+xml" else CSP
        self._headers(200, ctype, size, {"Cache-Control": "no-cache"}, csp=csp)
        if self.command != "HEAD":
            with open(p, "rb") as f:
                shutil.copyfileobj(f, self.wfile)


def open_with_default_app(path: str) -> None:
    """Öffnet eine Datei im Standardprogramm (macOS: Vorschau für PDF). Der Pfad ist absolut,
    kann also nicht als Schalter von „open“ gelesen werden."""
    if not os.path.isabs(path):
        raise OSError("Pfad ist nicht absolut")
    subprocess.run(["open", path], check=False, timeout=30,
                   stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


def reveal_in_finder(path: str) -> None:
    """Zeigt die Datei im Finder (markiert)."""
    if not os.path.isabs(path):
        raise OSError("Pfad ist nicht absolut")
    subprocess.run(["open", "-R", path], check=False, timeout=30,
                   stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


def make_server(home: Path, token: str, port: int = 0, opener=None, revealer=None, runner=None,
                urlopen=None, update_fetch=None, paperless_fetch=None, resolve=None) -> ThreadingHTTPServer:
    return _Server(("127.0.0.1", port), Handler, home, token, opener or open_with_default_app,
                   revealer or reveal_in_finder, runner, urlopen, update_fetch, paperless_fetch, resolve)


def _setup_log(home: Path) -> None:
    d = Path(home) / "logs"
    d.mkdir(parents=True, exist_ok=True)
    f = d / "core.log"
    try:
        if f.exists() and f.stat().st_size > 1024 * 1024:
            data = f.read_bytes()[-512 * 1024:]
            f.write_bytes(data)
    except OSError:
        pass
    h = logging.FileHandler(f, encoding="utf-8")
    h.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(message)s"))
    log.handlers[:] = [h]
    log.setLevel(logging.INFO)
    log.propagate = False


def _index_all(home: Path) -> None:
    try:
        vaults = load_registry(home)
    except ValueError as e:
        log.error("vaults.json: %s", e)
        return
    for v in vaults:
        try:
            r = api.reindex(home, v.id, force=True)
            log.info("Tresor %s eingelesen: %s Notizen", v.id, r.get("report", {}).get("notes"))
        except Exception:
            log.error("Einlesen %s fehlgeschlagen\n%s", v.id, traceback.format_exc())


def parent_pid(env) -> "int | None":
    """Kennung der App, die den Kern gestartet hat (THEBRAIN_PARENT_PID), sonst None."""
    try:
        pid = int(env.get("THEBRAIN_PARENT_PID", ""))
    except ValueError:
        return None
    return pid if pid > 1 else None


def watch_parent(pid: int, stop, getppid=os.getppid, sleep=None, interval: float = 1.0) -> None:
    """Beendet den Kern, sobald die App weg ist (hart beendet oder abgestürzt). Dann hängt der Kern an launchd
    und os.getppid() liefert eine andere Kennung."""
    if sleep is None:
        import time
        sleep = time.sleep
    while getppid() == pid:
        sleep(interval)
    log.info("App %s ist beendet, Kern beendet sich auch", pid)
    stop()


def watch_runs(home: Path, stop: threading.Event, every: float = 5.0) -> None:
    """Wächter für Hintergrund-Läufe: bricht nach der Höchstdauer aus den Einstellungen ab (V17)."""
    from datetime import datetime
    while not stop.wait(every):
        try:
            runs.tick(datetime.now, settings.load(home)["run_minutes"])
        except Exception:
            log.error("Wächter für Läufe\n%s", traceback.format_exc())


def serve(home: Path, port: int = 0, token: "str | None" = None, open_browser: bool = False) -> int:
    home = Path(home)
    home.mkdir(parents=True, exist_ok=True)
    _setup_log(home)
    token = token or os.environ.get("THEBRAIN_TOKEN") or ""
    generated = not token
    if generated:
        token = secrets.token_urlsafe(32)
    server = make_server(home, token, port)
    real_port = server.server_address[1]
    print(f"THEBRAIN_READY port={real_port}", flush=True)
    url = f"http://127.0.0.1:{real_port}/?t={token}"
    if generated:
        print(f"Im Browser öffnen: {url}", flush=True)
    log.info("Server gestartet auf Port %s", real_port)

    def stop(*_):
        threading.Thread(target=server.shutdown, daemon=True).start()

    signal.signal(signal.SIGTERM, stop)
    signal.signal(signal.SIGINT, stop)
    pid = parent_pid(os.environ)
    if pid:
        threading.Thread(target=watch_parent, args=(pid, stop), daemon=True).start()
    watch_stop = threading.Event()

    def start_watch():
        def reindex(vid: str) -> bool:
            try:
                return not api.reindex(home, vid, force=True).get("skipped")
            except api.ApiError as e:
                log.error("Einlesen %s fehlgeschlagen: %s", vid, e.message)
                return False
        w = watch.Watcher(home, reindex)
        w.tick()  # Ausgangsstand vor dem ersten Einlesen: Änderungen währenddessen gehen nicht verloren
        _index_all(home)
        watch.run(w, watch_stop)

    threading.Thread(target=start_watch, daemon=True).start()
    threading.Thread(target=watch_runs, args=(home, watch_stop), daemon=True).start()
    if open_browser:
        import webbrowser
        webbrowser.open(url)
    try:
        server.serve_forever()
    finally:
        watch_stop.set()
        runs.stop_all()
        server.server_close()
        log.info("Server beendet")
    return 0
