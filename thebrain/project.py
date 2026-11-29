"""Projektordner aus einer Planung: erst Vorschau, dann alles oder nichts schreiben.

Liegen im Vorlagen-Ordner des Tresors „Projekt-CLAUDE.md“ oder „Projekt-STATUS.md“, haben sie
Vorrang vor den eingebauten Vorlagen. Platzhalter: {{titel}}, {{ziel}}, {{aufgabe}}, {{datum}}.
Skills: eingebaute Vorschläge und eigene aus <Vorlagen>/Skills/<name>.md.
"""
import os
import posixpath
import re
from datetime import datetime
from pathlib import Path

from . import plans
from . import vaultwrite as vw
from .config import VaultConfig
from .prompt import section_of

TEMPLATE_MAX = 200_000
_SKILL_NAME = re.compile(r"^[a-z0-9][a-z0-9-]{0,63}$")

BUILTIN_CLAUDE = """# {{titel}}

## Ziel
{{ziel}}

## Arbeitsweise
- Lies zuerst STATUS.md und PLANUNG.md.
- Halte STATUS.md am Ende jeder Sitzung aktuell: was erledigt ist, was offen bleibt.
- Frag nach, wenn etwas unklar ist, statt zu raten.
- Keine Zugangsdaten in Dateien oder Commits.
"""

BUILTIN_STATUS = """# Stand: {{titel}}

Angelegt am {{datum}} aus der Vorplanung.

## Nächste Aufgabe
{{aufgabe}}

## Erledigt
- (noch nichts)

## Offen
- (siehe PLANUNG.md)
"""

BUILTIN_SKILLS = {
    "uebergabe": ("Übergabe am Sitzungsende",
                  "Am Ende einer Sitzung eine Übergabe schreiben, damit die nächste Sitzung ohne Rückfragen weitermachen kann.",
                  "# Übergabe am Sitzungsende\n\n"
                  "Wenn die Sitzung endet oder der Nutzer „Schluss“ sagt:\n\n"
                  "1. STATUS.md aktualisieren: was erledigt ist, was davon abweicht, was offen bleibt.\n"
                  "2. Offene Entscheidungen für den Nutzer als Liste aufschreiben.\n"
                  "3. Einen kopierbaren Auftrag für die nächste Sitzung formulieren.\n"),
    "tests-vor-push": ("Tests vor jedem Push",
                       "Vor jedem Push alle Tests laufen lassen; rote Tests blockieren den Push.",
                       "# Tests vor jedem Push\n\n"
                       "- Vor jedem `git push` die Tests des Projekts vollständig laufen lassen.\n"
                       "- Schlägt ein Test fehl, nicht pushen, sondern erst den Fehler beheben.\n"
                       "- Tests dürfen nicht von Datum oder Uhrzeit abhängen.\n"),
    "einfache-sprache": ("Einfache Sprache",
                         "Antworten und Texte auf Deutsch in einfacher Sprache, kurz und ohne unnötige Anglizismen.",
                         "# Einfache Sprache\n\n"
                         "- Antworte auf Deutsch, kurz und sachlich.\n"
                         "- Nutze deutsche Wörter, wo es gängige gibt (Sicherung statt Backup).\n"
                         "- Wenn der Nutzer etwas tun muss: nummerierte Schritte mit genauem Befehl.\n"),
}


def _read_template(root: Path, rel: str):
    try:
        p = vw.target(root, rel)
    except (OSError, ValueError):
        return None
    if not p.is_file() or p.is_symlink() or p.stat().st_size > TEMPLATE_MAX:
        return None
    return p.read_text(encoding="utf-8", errors="replace")


def available_skills(root: Path, vault: VaultConfig) -> list:
    """[{"name", "title", "source"}]: eingebaute plus eigene aus <Vorlagen>/Skills/*.md."""
    out = [{"name": k, "title": v[0], "source": "eingebaut"} for k, v in BUILTIN_SKILLS.items()]
    try:
        folder = vw.target(root, f"{vault.template_dir}/Skills")
    except (OSError, ValueError):
        return out
    if folder.is_dir() and not folder.is_symlink():
        for p in sorted(folder.iterdir()):
            stem = p.stem.lower()
            if p.suffix.lower() == ".md" and p.is_file() and not p.is_symlink() and _SKILL_NAME.match(stem):
                out = [s for s in out if s["name"] != stem]
                out.append({"name": stem, "title": p.stem, "source": "Tresor"})
    return out


def _skill_file(root: Path, vault: VaultConfig, name: str) -> str:
    own = _read_template(root, f"{vault.template_dir}/Skills/{name}.md")
    if own is not None:
        if own.startswith("---"):
            return own
        return f"---\nname: {name}\ndescription: Eigene Vorlage aus dem Tresor.\n---\n\n{own}"
    title, desc, body = BUILTIN_SKILLS[name]
    return f"---\nname: {name}\ndescription: {desc}\n---\n\n{body}"


def _sections(blocks: list) -> dict:
    """Text der Abschnitte Ziel (0) und Aufgabe (2) aus der Planung."""
    out, cur = {0: [], 2: []}, None
    for b in blocks:
        if b["type"] == "heading":
            idx = section_of(b.get("text", ""))
            if idx is not None or b.get("level", 2) <= 2:
                cur = idx
            continue
        if cur in out and b["type"] in ("text", "table", "code"):
            out[cur].append(plans.serialize([b]).strip())
    return {k: "\n\n".join(v).strip() for k, v in out.items()}


def _fill(template: str, values: dict) -> str:
    for k, v in values.items():
        template = template.replace("{{" + k + "}}", v)
    return template


def _plan_copy(root: Path, vault: VaultConfig, plan_id: str, folder: str) -> str:
    """Planung als Kopie; Bildverweise zeigen weiter auf die Bilder im Vorplanungs-Ordner."""
    raw = vw.target(root, plans.plan_rel(vault, plan_id)).read_text(encoding="utf-8", errors="replace")
    fm, body = plans.split_frontmatter(raw)
    blocks = plans.parse_blocks(body)
    for b in blocks:
        if b["type"] == "image" and not re.match(r"^[a-z]+:", b["src"]):
            b["src"] = posixpath.relpath(posixpath.join(vault.plan_dir, b["src"]), folder)
    return fm + "\n" + plans.serialize(blocks) if fm else plans.serialize(blocks)


def _exists_casefold(parent: Path, name: str) -> bool:
    if not parent.is_dir():
        return False
    low = name.casefold()
    return any(p.name.casefold() == low for p in parent.iterdir())


def preview(root: Path, vault: VaultConfig, plan_id: str, name, skills, now: datetime) -> dict:
    plan = plans.load_plan(root, vault, plan_id)
    stem = vw.safe_stem(name if isinstance(name, str) and name.strip() else plan["title"])
    folder = vw.check_rel(f"{vault.project_dir}/{stem}")
    known = {s["name"] for s in available_skills(root, vault)}
    if not isinstance(skills, list) or len(skills) > 50:
        raise ValueError("Ungültige Skill-Auswahl.")
    chosen = []
    for s in skills:
        if not isinstance(s, str) or not _SKILL_NAME.match(s) or s not in known:
            raise ValueError(f"Unbekannter Skill „{s}“.")
        if s not in chosen:
            chosen.append(s)
    sec = _sections(plan["blocks"])
    values = {"titel": plan["title"], "ziel": sec[0] or "(noch offen)", "aufgabe": sec[2] or "(noch offen)",
              "datum": f"{now:%d.%m.%Y}"}
    tdir = vault.template_dir
    claude = _read_template(root, f"{tdir}/Projekt-CLAUDE.md")
    status = _read_template(root, f"{tdir}/Projekt-STATUS.md")
    files = [
        {"path": f"{folder}/CLAUDE.md", "content": _fill(claude if claude is not None else BUILTIN_CLAUDE, values),
         "source": "Tresor-Vorlage" if claude is not None else "eingebaut"},
        {"path": f"{folder}/STATUS.md", "content": _fill(status if status is not None else BUILTIN_STATUS, values),
         "source": "Tresor-Vorlage" if status is not None else "eingebaut"},
        {"path": f"{folder}/PLANUNG.md", "content": _plan_copy(root, vault, plan_id, folder), "source": "Planung"},
    ]
    for s in chosen:
        files.append({"path": f"{folder}/.claude/skills/{s}/SKILL.md", "content": _skill_file(root, vault, s),
                      "source": "Skill"})
    parent = root / vault.project_dir
    return {"folder": folder, "name": stem, "exists": _exists_casefold(parent, stem), "files": files,
            "skills": available_skills(root, vault)}


def create(root: Path, vault: VaultConfig, plan_id: str, name, skills, now: datetime) -> dict:
    """Schreibt alles oder nichts. Gibt es den Ordner schon, wird nichts geschrieben."""
    pv = preview(root, vault, plan_id, name, skills, now)
    if pv["exists"]:
        raise FileExistsError(f"Den Ordner „{pv['folder']}“ gibt es schon. Bitte einen anderen Namen wählen.")
    parent = vw.make_dirs(root, vault.project_dir)
    target_dir = parent / pv["name"]
    os.mkdir(target_dir)  # schlägt fehl, wenn es ihn inzwischen gibt
    written, dirs = [], [target_dir]
    try:
        for f in pv["files"]:
            rel = f["path"]
            sub = posixpath.dirname(rel)
            if sub != pv["folder"]:
                d = vw.target(root, sub)
                missing = []
                while not d.exists() and d != target_dir:
                    missing.append(d)
                    d = d.parent
                vw.make_dirs(root, sub)
                dirs.extend(reversed(missing))
            written.append(vw.create_file(root, rel, f["content"].encode("utf-8")))
    except BaseException:
        # Nur Dateien und Ordner zurücknehmen, die dieser Aufruf gerade selbst angelegt hat
        for p in reversed(written):
            try:
                p.unlink()
            except OSError:
                pass
        for d in reversed(dirs):
            try:
                d.rmdir()
            except OSError:
                pass
        raise
    return {"folder": pv["folder"], "files": [f["path"] for f in pv["files"]]}
