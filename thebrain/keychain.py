"""API-Schlüssel im macOS-Schlüsselbund, über Apples Befehl /usr/bin/security.

Der Schlüssel geht beim Eintragen über die Standardeingabe an „security -i“, nie über die
Befehlszeile (dort wäre er für andere Programme sichtbar). Er wird nie in eine Datei, ins
Protokoll oder in eine Antwort geschrieben.
"""
import re
import subprocess

SECURITY = "/usr/bin/security"
SERVICES = {"claude": "The Brain 2.0 – Claude API", "paperless": "The Brain 2.0 – Paperless"}
SERVICE = SERVICES["claude"]   # bisheriger Eintrag bleibt gültig
ACCOUNT = "thebrain"
KEY_FORMAT = re.compile(r"^[A-Za-z0-9_-]{20,300}$")
FORMATS = {"claude": KEY_FORMAT, "paperless": re.compile(r"^[A-Za-z0-9]{20,200}$")}
MISSING = {"claude": "Kein API-Schlüssel im Schlüsselbund. Bitte in den Einstellungen eintragen.",
           "paperless": "Kein Paperless-Token im Schlüsselbund. Bitte in den Einstellungen eintragen."}


class KeychainError(Exception):
    pass


def run(args, input_text=None):
    """Standard-Runner: (Rückgabewert, Ausgabe). Fehlt security (kein Mac), gilt das als Fehler."""
    try:
        r = subprocess.run(args, input=input_text, capture_output=True, text=True, timeout=15)
    except (OSError, subprocess.SubprocessError):
        return 127, ""
    return r.returncode, r.stdout


def _service(service: str) -> str:
    if service not in SERVICES:
        raise ValueError("Unbekannter Dienst.")
    return SERVICES[service]


def check_key(key, service: str = "claude") -> str:
    _service(service)
    if not isinstance(key, str):
        raise ValueError("Ungültiger Schlüssel.")
    key = key.strip()
    if not FORMATS[service].match(key):
        if service == "paperless":
            raise ValueError("Der Token hat nicht das erwartete Format (20 bis 200 Buchstaben und Ziffern).")
        raise ValueError("Der Schlüssel hat nicht das erwartete Format (Buchstaben, Ziffern, - und _).")
    return key


def set_key(key, runner=run, service: str = "claude") -> None:
    name = _service(service)
    key = check_key(key, service)
    cmd = f'add-generic-password -U -a {ACCOUNT} -s "{name}" -l "{name}" -w {key}\n'
    code, _ = runner([SECURITY, "-i"], cmd)
    if code != 0:
        raise KeychainError("Der Schlüssel konnte nicht im Schlüsselbund gespeichert werden.")


def has_key(runner=run, service: str = "claude") -> bool:
    code, _ = runner([SECURITY, "find-generic-password", "-a", ACCOUNT, "-s", _service(service)], None)
    return code == 0


def get_key(runner=run, service: str = "claude") -> str:
    code, out = runner([SECURITY, "find-generic-password", "-a", ACCOUNT, "-s", _service(service), "-w"], None)
    key = (out or "").strip()
    if code != 0 or not FORMATS[service].match(key):
        raise KeychainError(MISSING[service])
    return key


def delete_key(runner=run, service: str = "claude") -> None:
    runner([SECURITY, "delete-generic-password", "-a", ACCOUNT, "-s", _service(service)], None)
