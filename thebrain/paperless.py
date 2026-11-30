"""Paperless-ngx lesend anbinden (Stufe 6, V20–V25). Nur der Kern spricht mit Paperless.

Regeln:
- Nur lesen: ausschließlich GET-Anfragen. Senden an Paperless ist bewusst nicht vorgesehen.
- Der Token liegt im Schlüsselbund und geht nur als Kopfzeile „Authorization: Token …“ an die eingestellte
  Adresse, nie bei einer Weiterleitung (unredirected header), nie in Antworten, Fehlermeldungen, Protokoll
  oder Dateinamen.
- HTTP ohne Verschlüsselung nur im Heimnetz (check_url), sonst https.
- Zeitlimit 5 s (Suche 3 s). Fehler werden zu kurzen deutschen Meldungen.
- Namen von Korrespondenten, Dokumenttypen und Tags bleiben 5 Minuten im Speicher (Uhr als Parameter).
"""
import html
import ipaddress
import json
import os
import re
import socket
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

TIMEOUT = 5
SEARCH_TIMEOUT = 3
NAMES_TTL = 300
PAGE_SIZE = 25
NAME_PAGES = 20            # höchstens so viele Seiten je Namensliste
JSON_MAX = 8 * 1024 * 1024
PREVIEW_MAX = 100 * 1024 * 1024
SNIPPET = 240
LOCAL_SUFFIXES = (".local", ".lan", ".home.arpa", ".fritz.box", ".internal")
SETTINGS_FILE = "paperless.json"


class PaperlessError(Exception):
    """Paperless meldet einen Fehler (Text ohne Token)."""


class Unreachable(PaperlessError):
    """Paperless ist nicht erreichbar oder antwortet nicht rechtzeitig."""


class Denied(PaperlessError):
    """Paperless lehnt den Token ab."""


class NotFound(PaperlessError):
    pass


class TooLarge(PaperlessError):
    pass


# --- Adresse prüfen ------------------------------------------------------------------------
def _private_ip(text: str) -> bool:
    try:
        ip = ipaddress.ip_address(text)
    except ValueError:
        return False
    if ip.version == 6 and ip.ipv4_mapped:
        ip = ip.ipv4_mapped
    return ip.is_private or ip.is_loopback or ip.is_link_local


def _resolve(host: str) -> list:
    try:
        return sorted({x[4][0] for x in socket.getaddrinfo(host, None)})
    except (OSError, UnicodeError):
        return []


def is_local_host(host: str, resolve=_resolve) -> bool:
    """Heimnetz: localhost, *.local (und übliche Heimnetz-Endungen), private Adressen, oder ein Name, der nur auf
    private Adressen zeigt."""
    host = (host or "").strip().lower().rstrip(".")
    if not host:
        return False
    if host == "localhost" or host.endswith(LOCAL_SUFFIXES) or _private_ip(host):
        return True
    if re.match(r"^[0-9.:]+$", host):
        return False  # öffentliche IP-Adresse
    addrs = resolve(host)
    return bool(addrs) and all(_private_ip(a) for a in addrs)


def check_url(url, resolve=_resolve) -> str:
    """Prüft die Adresse und gibt sie ohne Schrägstrich am Ende zurück. HTTP nur im Heimnetz (V21)."""
    if not isinstance(url, str) or not url.strip() or len(url) > 300:
        raise ValueError("Bitte eine Adresse eintragen, z. B. nas.local:8000")
    url = url.strip()
    if "://" not in url:
        url = "http://" + url  # „nas.local:8000“ wie im Browser
    try:
        u = urllib.parse.urlsplit(url)
        port = u.port
    except ValueError:
        raise ValueError("Die Adresse ist ungültig.") from None
    if u.scheme not in ("http", "https") or not u.hostname:
        raise ValueError("Die Adresse muss mit http:// oder https:// beginnen.")
    if u.username or u.password or "@" in u.netloc:
        raise ValueError("Bitte keine Zugangsdaten in die Adresse schreiben. Der Token gehört in das eigene Feld.")
    if u.query or u.fragment:
        raise ValueError("Bitte nur die Adresse ohne ? oder # eintragen.")
    if u.scheme == "http" and not is_local_host(u.hostname, resolve):
        raise ValueError("Ohne Verschlüsselung (http) nur im Heimnetz. Für andere Adressen bitte https verwenden.")
    path = u.path.rstrip("/")
    if path.endswith("/api"):
        path = path[:-4]
    host = u.hostname if ":" not in u.hostname else f"[{u.hostname}]"
    return f"{u.scheme}://{host}{':' + str(port) if port else ''}{path}"


# --- Einstellungen (Adresse, Schalter) ------------------------------------------------------
def load_settings(home) -> dict:
    out = {"enabled": False, "url": ""}
    try:
        data = json.loads((Path(home) / SETTINGS_FILE).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return out
    if isinstance(data, dict):
        if isinstance(data.get("enabled"), bool):
            out["enabled"] = data["enabled"]
        if isinstance(data.get("url"), str) and len(data["url"]) <= 300:
            out["url"] = data["url"]
    return out


def save_settings(home, body, resolve=_resolve) -> dict:
    if not isinstance(body, dict):
        raise ValueError("Ungültige Anfrage.")
    s = load_settings(home)
    if "url" in body:
        s["url"] = check_url(body["url"], resolve) if (body["url"] or "").strip() else ""
    if "enabled" in body:
        if not isinstance(body["enabled"], bool):
            raise ValueError("Ungültiger Schalter.")
        s["enabled"] = body["enabled"]
    if s["enabled"] and not s["url"]:
        raise ValueError("Zum Einschalten fehlt die Adresse.")
    home = Path(home)
    home.mkdir(parents=True, exist_ok=True)
    tmp = home / (SETTINGS_FILE + ".tmp")
    tmp.write_text(json.dumps(s, ensure_ascii=False, indent=1), encoding="utf-8")
    os.chmod(tmp, 0o600)
    os.replace(tmp, home / SETTINGS_FILE)
    return s


# --- Abruf ----------------------------------------------------------------------------------
def _plain(text) -> str:
    """Treffer-Ausschnitt von Paperless (HTML mit <span class="match">) als reiner Text."""
    t = re.sub(r"<[^>]{0,200}>", "", str(text or ""))
    return " ".join(html.unescape(t).split())


def _date(value) -> str:
    m = re.match(r"^(\d{4}-\d{2}-\d{2})", str(value or ""))
    return m.group(1) if m else ""


_names_lock = threading.Lock()
_names_cache: dict = {}   # (url) -> (zeit, namen)


class Client:
    """Lesender Zugriff. fetch(req, timeout) verhält sich wie urllib.request.urlopen."""

    def __init__(self, url: str, token: str, fetch=None, clock=time.monotonic):
        self.url = url.rstrip("/")
        self._token = token
        self.fetch = fetch or urllib.request.urlopen
        self.clock = clock

    def __repr__(self):
        return f"Client({self.url!r})"

    def _clean(self, text) -> str:
        t = " ".join(str(text or "").split())
        if self._token:
            t = t.replace(self._token, "***")
        return t[:200]

    def _request(self, path: str, params=None, accept="application/json") -> urllib.request.Request:
        q = ("?" + urllib.parse.urlencode(params)) if params else ""
        req = urllib.request.Request(self.url + path + q, method="GET", headers={"Accept": accept,
                                                                                  "User-Agent": "TheBrain"})
        req.add_unredirected_header("Authorization", "Token " + self._token)
        return req

    def _open(self, path: str, params=None, timeout=TIMEOUT, accept="application/json"):
        try:
            return self.fetch(self._request(path, params, accept), timeout=timeout)
        except urllib.error.HTTPError as e:
            try:
                e.close()
            except Exception:  # noqa: BLE001
                pass
            if e.code in (401, 403):
                raise Denied("Paperless lehnt den Token ab. Bitte in den Einstellungen prüfen.") from None
            if e.code == 404:
                raise NotFound("Dieses Dokument gibt es in Paperless nicht (mehr).") from None
            raise PaperlessError(f"Paperless meldet einen Fehler ({e.code}).") from None
        except (urllib.error.URLError, OSError, ValueError) as e:
            reason = getattr(e, "reason", e)
            detail = self._clean(reason)
            raise Unreachable("Paperless ist nicht erreichbar." + (f" ({detail})" if detail else "")) from None

    def _json(self, path: str, params=None, timeout=TIMEOUT):
        resp = self._open(path, params, timeout)
        try:
            with resp:
                data = resp.read(JSON_MAX + 1)
                headers = getattr(resp, "headers", {}) or {}
        except (OSError, ValueError) as e:
            raise Unreachable("Paperless ist nicht erreichbar. (" + self._clean(e) + ")") from None
        if len(data) > JSON_MAX:
            raise PaperlessError("Die Antwort von Paperless ist zu groß.")
        try:
            out = json.loads(data.decode("utf-8"))
        except (UnicodeDecodeError, ValueError):
            raise PaperlessError("Paperless hat keine lesbare Antwort geschickt. Stimmt die Adresse?") from None
        return out, headers

    # Namen (Korrespondenten, Dokumenttypen, Tags), 5 Minuten zwischengespeichert
    def names(self) -> dict:
        now = self.clock()
        with _names_lock:
            hit = _names_cache.get(self.url)
            if hit and now - hit[0] < NAMES_TTL:
                return hit[1]
        out = {}
        for key, path in (("correspondents", "/api/correspondents/"), ("document_types", "/api/document_types/"),
                          ("tags", "/api/tags/")):
            out[key] = {}
            for page in range(1, NAME_PAGES + 1):
                data, _ = self._json(path, {"page_size": 100, "page": page})
                results = (data.get("results") or []) if isinstance(data, dict) else []
                for x in results:
                    if isinstance(x, dict) and isinstance(x.get("id"), int):
                        out[key][x["id"]] = str(x.get("name") or "")[:200]
                if not (isinstance(data, dict) and data.get("next")):
                    break
        with _names_lock:
            _names_cache[self.url] = (now, out)
        return out

    def _map(self, d: dict, names: dict, full: bool = False) -> dict:
        tags = [names["tags"].get(t, "") for t in d.get("tags") or [] if isinstance(t, int)]
        hit = d.get("__search_hit__") if isinstance(d.get("__search_hit__"), dict) else {}
        snippet = _plain(hit.get("highlights") or hit.get("note_highlights") or "")
        if not snippet:
            snippet = " ".join(str(d.get("content") or "").split())[:SNIPPET]
        out = {"id": d.get("id"), "title": str(d.get("title") or "")[:300], "created": _date(d.get("created")),
               "correspondent": names["correspondents"].get(d.get("correspondent"), ""),
               "document_type": names["document_types"].get(d.get("document_type"), ""),
               "tags": [t for t in tags if t], "snippet": snippet[:SNIPPET]}
        if full:
            out.update({"asn": d.get("archive_serial_number"), "content": str(d.get("content") or ""),
                        "added": _date(d.get("added")), "original_file_name": str(d.get("original_file_name") or ""),
                        "mime_type": str(d.get("mime_type") or ""), "archived": bool(d.get("archived_file_name")),
                        "link": self.url + f"/documents/{d.get('id')}/details"})
        return out

    def _list(self, params: dict, timeout=TIMEOUT) -> dict:
        data, _ = self._json("/api/documents/", params, timeout)
        if not isinstance(data, dict):
            raise PaperlessError("Unerwartete Antwort von Paperless.")
        names = self.names()
        results = [self._map(d, names) for d in data.get("results") or [] if isinstance(d, dict)]
        return {"count": int(data.get("count") or 0), "results": results, "more": bool(data.get("next"))}

    def info(self) -> dict:
        data, headers = self._json("/api/documents/", {"page_size": 1, "fields": "id"})
        if not isinstance(data, dict) or "count" not in data:
            raise PaperlessError("Das sieht nicht nach Paperless aus. Stimmt die Adresse?")
        get = headers.get if hasattr(headers, "get") else (lambda k, d=None: d)
        return {"count": int(data.get("count") or 0), "version": str(get("X-Version", "") or "")[:40],
                "api_version": str(get("X-Api-Version", "") or "")[:10]}

    def search(self, q: str, page: int = 1, page_size: int = PAGE_SIZE, timeout=SEARCH_TIMEOUT) -> dict:
        return self._list({"query": q, "page": max(1, int(page)), "page_size": page_size}, timeout)

    def inbox(self, page: int = 1, page_size: int = PAGE_SIZE) -> dict:
        return self._list({"is_in_inbox": "true", "ordering": "-added", "page": max(1, int(page)),
                           "page_size": page_size})

    def inbox_count(self) -> int:
        data, _ = self._json("/api/documents/", {"is_in_inbox": "true", "page_size": 1, "fields": "id"})
        return int(data.get("count") or 0) if isinstance(data, dict) else 0

    def similar(self, doc_id: int, page_size: int = 5) -> dict:
        return self._list({"more_like_id": int(doc_id), "page_size": page_size})

    def document(self, doc_id: int) -> dict:
        data, _ = self._json(f"/api/documents/{int(doc_id)}/")
        if not isinstance(data, dict):
            raise PaperlessError("Unerwartete Antwort von Paperless.")
        out = self._map(data, self.names(), full=True)
        notes = data.get("notes")
        out["notes"] = self._notes(notes) if isinstance(notes, list) else self.notes(doc_id)
        return out

    @staticmethod
    def _notes(items) -> list:
        out = []
        for n in items or []:
            if isinstance(n, dict) and n.get("note"):
                user = n.get("user")
                if isinstance(user, dict):
                    user = user.get("username") or ""
                out.append({"note": str(n["note"])[:5000], "created": _date(n.get("created")),
                            "user": str(user or "") if not isinstance(user, int) else ""})
        return out

    def notes(self, doc_id: int) -> list:
        try:
            data, _ = self._json(f"/api/documents/{int(doc_id)}/notes/")
        except NotFound:
            return []
        return self._notes(data if isinstance(data, list) else (data or {}).get("results"))

    def preview(self, doc_id: int, limit: int = PREVIEW_MAX):
        """Archivierte PDF (mit Textebene) als (Daten, Inhaltstyp). Über limit → TooLarge."""
        resp = self._open(f"/api/documents/{int(doc_id)}/preview/", accept="application/pdf, */*", timeout=30)
        try:
            with resp:
                headers = getattr(resp, "headers", {}) or {}
                ctype = headers.get("Content-Type", "application/pdf") if hasattr(headers, "get") else "application/pdf"
                data = resp.read(limit + 1)
        except (OSError, ValueError) as e:
            raise Unreachable("Paperless ist nicht erreichbar. (" + self._clean(e) + ")") from None
        if len(data) > limit:
            raise TooLarge("Das Dokument ist für die Vorschau zu groß.")
        ctype = str(ctype).split(";")[0].strip().lower()
        if not re.match(r"^[a-z]+/[a-z0-9.+-]+$", ctype):
            ctype = "application/octet-stream"
        return data, ctype


def clear_cache() -> None:
    with _names_lock:
        _names_cache.clear()
