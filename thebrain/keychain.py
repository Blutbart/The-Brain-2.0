"""API-Schlüssel im macOS-Schlüsselbund, über Apples Befehl /usr/bin/security.

Der Schlüssel geht beim Eintragen über die Standardeingabe an „security -i“, nie über die
Befehlszeile (dort wäre er für andere Programme sichtbar). Er wird nie in eine Datei, ins
Protokoll oder in eine Antwort geschrieben.
"""
import re
import subprocess

SECURITY = "/usr/bin/security"
SERVICE = "The Brain 2.0 – Claude API"
ACCOUNT = "thebrain"
KEY_FORMAT = re.compile(r"^[A-Za-z0-9_-]{20,300}$")


class KeychainError(Exception):
    pass


def run(args, input_text=None):
    """Standard-Runner: (Rückgabewert, Ausgabe). Fehlt security (kein Mac), gilt das als Fehler."""
    try:
        r = subprocess.run(args, input=input_text, capture_output=True, text=True, timeout=15)
    except (OSError, subprocess.SubprocessError):
        return 127, ""
    return r.returncode, r.stdout


def check_key(key) -> str:
    if not isinstance(key, str):
        raise ValueError("Ungültiger Schlüssel.")
    key = key.strip()
    if not KEY_FORMAT.match(key):
        raise ValueError("Der Schlüssel hat nicht das erwartete Format (Buchstaben, Ziffern, - und _).")
    return key


def set_key(key, runner=run) -> None:
    key = check_key(key)
    cmd = f'add-generic-password -U -a {ACCOUNT} -s "{SERVICE}" -l "{SERVICE}" -w {key}\n'
    code, _ = runner([SECURITY, "-i"], cmd)
    if code != 0:
        raise KeychainError("Der Schlüssel konnte nicht im Schlüsselbund gespeichert werden.")


def has_key(runner=run) -> bool:
    code, _ = runner([SECURITY, "find-generic-password", "-a", ACCOUNT, "-s", SERVICE], None)
    return code == 0


def get_key(runner=run) -> str:
    code, out = runner([SECURITY, "find-generic-password", "-a", ACCOUNT, "-s", SERVICE, "-w"], None)
    key = (out or "").strip()
    if code != 0 or not KEY_FORMAT.match(key):
        raise KeychainError("Kein API-Schlüssel im Schlüsselbund. Bitte in den Einstellungen eintragen.")
    return key


def delete_key(runner=run) -> None:
    runner([SECURITY, "delete-generic-password", "-a", ACCOUNT, "-s", SERVICE], None)
