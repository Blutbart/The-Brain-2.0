"""Einrichtungs-Assistent: neuen Tresor anlegen oder vorhandenen Ordner einrichten.

Zuerst eine Vorschau aller Ordner und Dateien, geschrieben wird erst nach „Anlegen“.
Vorhandenes wird nie überschrieben, nur ergänzt. Danach wird der Tresor eingebunden und die
Ordner-Einstellungen (Posteingang, Vorplanung, Projekte, Vorlagen) passend gesetzt.
"""
import os
import unicodedata
from pathlib import Path

from . import config
from . import project
from . import vaultwrite as vw

CLAUDE_MAX = 100_000

_SECOND_BRAIN_CLAUDE = """# {{name}}

Dieser Ordner ist ein Second Brain: Notizen in Markdown, verknüpft mit [[Wikilinks]].

## Aufbau
- **00 Posteingang**: Schnell Erfasstes. Regelmäßig sichten und einsortieren.
- **05 Vorplanung**: Planungen für Vorhaben, je eine Datei mit Bilderordner daneben.
- **10 Projekte**: Ein Ordner je Projekt mit CLAUDE.md und STATUS.md.
- **20 Wissen/Quellen**: Rohmaterial (Artikel, Mitschriften, Auszüge). Nicht verändern.
- **20 Wissen/Wiki**: Aufbereitetes Wissen, eine Notiz je Begriff, mit Verweisen auf die Quellen.
- **80 Archiv**: Erledigtes.
- **90 Vorlagen**: Vorlagen für neue Notizen und Projekte.

## Regeln für Claude
- Quellen nur lesen, nie ändern. Wissen entsteht im Wiki und verweist auf die Quellen.
- Neue Notizen bekommen einen Titel und Verweise auf verwandte Notizen.
- Nichts löschen. Vorschläge statt stiller Änderungen.
- Antworten auf Deutsch, kurz und einfach.
"""

_SIMPLE_CLAUDE = """# {{name}}

Notizen in Markdown, verknüpft mit [[Wikilinks]].

## Aufbau
- **Posteingang**: Schnell Erfasstes, später einsortieren.
- **Notizen**: Alles, was bleibt.
- **Projekte**: Ein Ordner je Projekt.
- **Archiv**: Erledigtes.

## Regeln für Claude
- Nichts löschen. Vorschläge statt stiller Änderungen.
- Antworten auf Deutsch, kurz und einfach.
"""

_EMPTY_CLAUDE = """# {{name}}

Hier stehen die Regeln für Claude in diesem Ordner.
"""

TEMPLATES = {
    "second-brain": {
        "title": "Second Brain",
        "desc": "Nummerierte Ordner: Posteingang, Vorplanung, Projekte, Wissen mit Quellen und Wiki, Archiv, Vorlagen. "
                "Passt zum Prinzip „Claude pflegt ein Wiki aus deinen Quellen“.",
        # Nummern davor halten die Reihenfolge im Finder fest (von Sven gewünscht, 30.11.)
        "folders": ["00 Posteingang", "05 Vorplanung", "10 Projekte", "20 Wissen/Quellen", "20 Wissen/Wiki",
                    "80 Archiv", "90 Vorlagen"],
        "files": {"90 Vorlagen/Projekt-CLAUDE.md": project.BUILTIN_CLAUDE,
                  "90 Vorlagen/Projekt-STATUS.md": project.BUILTIN_STATUS},
        "settings": {"inbox_dir": "00 Posteingang", "plan_dir": "05 Vorplanung", "project_dir": "10 Projekte",
                     "template_dir": "90 Vorlagen"},
        "claude_md": _SECOND_BRAIN_CLAUDE,
    },
    "einfach": {
        "title": "Einfach",
        "desc": "Posteingang, Notizen, Projekte und Archiv. Für den Anfang.",
        "folders": ["Posteingang", "Notizen", "Projekte", "Archiv"],
        "files": {},
        "settings": {"inbox_dir": "Posteingang", "plan_dir": "Notizen/Vorplanung", "project_dir": "Projekte",
                     "template_dir": "Notizen/Vorlagen"},
        "claude_md": _SIMPLE_CLAUDE,
    },
    "leer": {
        "title": "Leer",
        "desc": "Nur eine CLAUDE.md. Die Ordner legt die App an, wenn sie gebraucht werden.",
        "folders": [],
        "files": {},
        "settings": {},
        "claude_md": _EMPTY_CLAUDE,
    },
}


def list_templates() -> list:
    return [{"id": k, "title": t["title"], "desc": t["desc"], "folders": list(t["folders"]),
             "files": list(t["files"]), "claude_md": t["claude_md"]} for k, t in TEMPLATES.items()]


def check_name(name) -> str:
    if not isinstance(name, str):
        raise ValueError("Bitte einen Namen eingeben.")
    n = " ".join(unicodedata.normalize("NFC", name).split())
    if not n or n != vw.safe_stem(n, fallback="") or n.startswith("."):
        raise ValueError("Der Name darf keine Zeichen wie / \\ : * ? \" < > | # ^ [ ] enthalten und nicht mit einem Punkt beginnen.")
    return n


def _abs_dir(path, what: str) -> Path:
    if not isinstance(path, str) or not path.strip():
        raise ValueError(f"Bitte {what} wählen.")
    p = Path(path.strip()).expanduser()
    if not p.is_absolute():
        raise ValueError(f"{what[0].upper() + what[1:]} muss ein vollständiger Pfad sein.")
    if not p.is_dir():
        raise FileNotFoundError(f"Ordner nicht gefunden: {p}")
    return p


def _plan(home, mode, path, name, template, claude_md) -> dict:
    if template not in TEMPLATES:
        raise ValueError("Unbekannte Vorlage.")
    t = TEMPLATES[template]
    if mode == "new":
        parent = _abs_dir(path, "einen Ort")
        name = check_name(name)
        root = parent / name
        low = name.casefold()
        if any(p.name.casefold() == low for p in parent.iterdir()):
            raise FileExistsError(f"Am gewählten Ort gibt es „{name}“ schon. Bitte einen anderen Namen wählen.")
    elif mode == "existing":
        root = _abs_dir(path, "einen Ordner")
        name = check_name(name) if isinstance(name, str) and name.strip() else root.name
    else:
        raise ValueError("Ungültiger Weg.")
    resolved = str(root.resolve()) if root.exists() else str(root)
    vaults = config.load_registry(home)
    if any(v.path == resolved for v in vaults):
        raise ValueError("Dieser Ordner ist schon als Tresor eingebunden.")
    if any(v.id == config.slugify(name) for v in vaults):
        raise ValueError(f"Es gibt schon einen Tresor mit diesem Namen. Bitte einen anderen Namen wählen.")
    if claude_md is None:
        claude_md = t["claude_md"].replace("{{name}}", name)
    if not isinstance(claude_md, str) or len(claude_md) > CLAUDE_MAX:
        raise ValueError("Die CLAUDE.md ist zu lang.")
    items = []
    for f in t["folders"]:
        items.append({"path": f, "kind": "folder", "exists": (root / f).is_dir()})
    files = {"CLAUDE.md": claude_md, **t["files"]}
    for rel, content in files.items():
        items.append({"path": rel, "kind": "file", "exists": (root / rel).exists(), "content": content})
    return {"mode": mode, "root": str(root), "name": name, "template": template, "new_root": mode == "new",
            "items": items, "settings": dict(t["settings"]), "claude_md": claude_md}


def preview(home, mode, path, name, template, claude_md=None) -> dict:
    pv = _plan(home, mode, path, name, template, claude_md)
    for it in pv["items"]:
        it.pop("content", None)
    return pv


def apply(home, mode, path, name, template, claude_md=None) -> dict:
    """Legt Fehlendes an, bindet den Tresor ein und setzt die Ordner-Einstellungen."""
    pv = _plan(home, mode, path, name, template, claude_md)
    root = Path(pv["root"])
    if pv["new_root"]:
        os.mkdir(root)  # schlägt fehl, wenn es den Ordner inzwischen gibt
    created, kept = [], []
    for it in pv["items"]:
        if it["exists"]:
            kept.append(it["path"])
            continue
        if it["kind"] == "folder":
            vw.make_dirs(root, it["path"])
        else:
            parent = os.path.dirname(it["path"])
            if parent:
                vw.make_dirs(root, parent)
            try:
                vw.create_file(root, it["path"], it["content"].encode("utf-8"))
            except FileExistsError:
                kept.append(it["path"])
                continue
        created.append(it["path"])
    v = config.add_vault(home, root, pv["name"])
    if pv["settings"]:
        v = config.update_vault(home, v.id, **pv["settings"])
    return {"vault_id": v.id, "root": str(root), "created": created, "kept": kept}
