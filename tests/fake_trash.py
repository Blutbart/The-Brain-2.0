#!/usr/bin/env python3
"""Ersatz für die Mac-Hülle im Modus „--trash <Datei>“ (Tests, Linux).

Verschiebt die Datei in den Ordner aus FAKE_TRASH_DIR (wie der Papierkorb) und antwortet wie die Hülle mit JSON.
FAKE_TRASH_FAIL=1 simuliert einen Fehler.
"""
import json
import os
import sys
from pathlib import Path


def main(argv):
    if len(argv) != 3 or argv[1] != "--trash":
        print(json.dumps({"ok": False, "error": "Aufruf: --trash <Datei>"}))
        return 2
    if os.environ.get("FAKE_TRASH_FAIL") == "1":
        print(json.dumps({"ok": False, "error": "Papierkorb nicht erreichbar."}))
        return 1
    src = Path(argv[2])
    trash = Path(os.environ.get("FAKE_TRASH_DIR") or (Path.home() / ".fake-trash"))
    trash.mkdir(parents=True, exist_ok=True)
    dest = trash / src.name
    n = 1
    while dest.exists():
        n += 1
        dest = trash / f"{src.stem} {n}{src.suffix}"
    try:
        os.rename(src, dest)
    except OSError as e:
        print(json.dumps({"ok": False, "error": str(e)}))
        return 1
    print(json.dumps({"ok": True, "trashed": str(dest)}))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
