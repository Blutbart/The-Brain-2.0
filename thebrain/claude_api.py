"""Optionaler Aufruf der Claude-API, um einen Prompt-Entwurf zu schärfen.

Nur Standardbibliothek (urllib). Der Schlüssel steht nur im Kopf der Anfrage und taucht in
keiner Antwort, keiner Fehlermeldung und keinem Protokoll auf.
"""
import json
import urllib.error
import urllib.request

URL = "https://api.anthropic.com/v1/messages"
API_VERSION = "2026-10-21"
MAX_TOKENS = 16000
TIMEOUT = 300

SHARPEN_SYSTEM = (
    "Du überarbeitest Prompts, die später an Claude Code oder Claude gehen. "
    "Behalte die Gliederung (Ziel, Kontext, Aufgabe, Grenzen, Fertig wenn, Offene Punkte) und alle Fakten bei. "
    "Mach Ziel und Aufgabe eindeutig, streiche Doppeltes, ergänze fehlende Abnahmekriterien als Vorschlag "
    "und nenne Unklarheiten unter „Offene Punkte“. Erfinde keine Fakten. "
    "Antworte nur mit dem überarbeiteten Prompt auf Deutsch, ohne Einleitung."
)


class ApiCallError(Exception):
    pass


def build_request(key: str, model: str, prompt: str) -> urllib.request.Request:
    body = {
        "model": model,
        "max_tokens": MAX_TOKENS,
        "system": SHARPEN_SYSTEM,
        "messages": [{"role": "user", "content": prompt}],
    }
    return urllib.request.Request(
        URL, data=json.dumps(body).encode("utf-8"), method="POST",
        headers={"content-type": "application/json", "x-api-key": key, "anthropic-version": API_VERSION})


def _clean(msg: str, key: str) -> str:
    msg = str(msg)[:300]
    return msg.replace(key, "***") if key else msg


def parse_response(data: dict) -> str:
    if data.get("stop_reason") == "refusal":
        raise ApiCallError("Claude hat die Anfrage abgelehnt.")
    text = "".join(b.get("text", "") for b in data.get("content", []) if isinstance(b, dict) and b.get("type") == "text")
    if not text.strip():
        raise ApiCallError("Claude hat keinen Text geliefert.")
    if data.get("stop_reason") == "max_tokens":
        text += "\n\n… (Antwort wurde wegen der Länge abgeschnitten)"
    return text.strip() + "\n"


def sharpen(key: str, model: str, prompt: str, urlopen=urllib.request.urlopen) -> str:
    req = build_request(key, model, prompt)
    try:
        with urlopen(req, timeout=TIMEOUT) as r:
            data = json.loads(r.read().decode("utf-8"))
    except urllib.error.HTTPError as e:
        detail = ""
        try:
            detail = json.loads(e.read().decode("utf-8")).get("error", {}).get("message", "")
        except (ValueError, OSError, AttributeError):
            pass
        if e.code == 401:
            raise ApiCallError("Der API-Schlüssel wurde abgelehnt.") from None
        raise ApiCallError(_clean(f"Fehler der Claude-API ({e.code}): {detail}".rstrip(": "), key)) from None
    except (urllib.error.URLError, OSError, ValueError) as e:
        reason = getattr(e, "reason", e)
        raise ApiCallError(_clean(f"Die Claude-API ist nicht erreichbar: {reason}", key)) from None
    return parse_response(data)
