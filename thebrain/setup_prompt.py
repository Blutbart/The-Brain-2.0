"""Einrichtungs-Prompt für Claude Code (Stufe 8a).

Die App sammelt lokal und ohne KI einen Überblick über den Tresor (Ordner, Anweisungsdateien, Vorlagen, Tags,
Bereiche, Pflege-Zahlen, Ordner-Einstellungen) und baut daraus einen Auftrag an Claude Code: Struktur ansehen,
Vorschläge machen, nichts anlegen oder ändern, bevor der Mensch zustimmt.

Grundsätze:
- keine Notiztexte im Prompt; nur bei „Nachjustieren“ der Text vorhandener CLAUDE.md/AGENTS.md (gedeckelt)
- keine festen Ordnernamen: alle Namen kommen aus dem eingelesenen Tresor bzw. seinen Einstellungen
- keine Zugangsdaten; Größe begrenzt (PROMPT_LIMIT), Kürzen mit Hinweis
- der zuletzt erzeugte Prompt liegt in den App-Daten, nie im Tresor (K7)
"""
import json
import os
import tempfile
import unicodedata
from pathlib import Path

from . import care, config
from .scan import _split_rules, scan_vault

MODES = ("first", "followup")
MAX_DEPTH = 3
MAX_FOLDERS = 150
TOP_TAGS = 20
RULES_MAX = 20_000          # Zeichen aus vorhandenen Anweisungsdateien (nur „Nachjustieren“)
INTENT_MAX = 4_000
PROMPT_LIMIT = 40_000
CLAUDE_DIR_MAX = 100        # Namen aus .claude/
TEMPLATES_MAX = 60
RULE_FILES = ("CLAUDE.md", "AGENTS.md")
LAST_FILE = "einrichtungs-prompt.json"


def _skip_dir(rel_dir: str, d: str, rules) -> bool:
    """Ordner überspringen: versteckt, Verknüpfung oder ausgeschlossen (Ausschlussregeln des Tresors)."""
    root_dirs, dir_names, _ = rules
    rel = d if rel_dir == "." else rel_dir.replace(os.sep, "/") + "/" + d
    nd = unicodedata.normalize("NFC", d)
    return d.startswith(".") or nd in dir_names or unicodedata.normalize("NFC", rel) in root_dirs


def _folders(root: Path, exclude, notes: list) -> list:
    """[(Ordner, Zahl der Notizen darin samt Unterordnern)] bis Tiefe MAX_DEPTH, höchstens MAX_FOLDERS."""
    counts: dict = {}
    for rel in notes:
        parts = rel.split("/")[:-1]
        for k in range(1, min(len(parts), MAX_DEPTH) + 1):
            key = "/".join(parts[:k])
            counts[key] = counts.get(key, 0) + 1
    # auch leere Ordner zeigen (z. B. frisch angelegte Struktur); versteckte, ausgeschlossene und Verknüpfungen nicht
    rules = _split_rules(exclude or ())
    for dirpath, dirnames, _ in os.walk(root):
        rel_dir = os.path.relpath(dirpath, root)
        depth = 0 if rel_dir == "." else rel_dir.count(os.sep) + 1
        dirnames[:] = sorted(d for d in dirnames if not _skip_dir(rel_dir, d, rules) and not os.path.islink(os.path.join(dirpath, d)))
        if depth >= MAX_DEPTH:
            dirnames[:] = []
        for d in dirnames:
            key = d if rel_dir == "." else rel_dir.replace(os.sep, "/") + "/" + d
            counts.setdefault(key, 0)
    rows = sorted(counts.items(), key=lambda kv: kv[0].casefold())
    return rows


def _rule_files(root: Path, exclude=()) -> list:
    """Vorhandene Anweisungsdateien bis Tiefe MAX_DEPTH (Pfade), ohne ausgeschlossene Ordner."""
    out = []
    rules = _split_rules(exclude or ())
    for dirpath, dirnames, filenames in os.walk(root):
        rel_dir = os.path.relpath(dirpath, root)
        depth = 0 if rel_dir == "." else rel_dir.count(os.sep) + 1
        dirnames[:] = sorted(d for d in dirnames if not _skip_dir(rel_dir, d, rules) and not os.path.islink(os.path.join(dirpath, d)))
        if depth >= MAX_DEPTH:
            dirnames[:] = []
        for f in sorted(filenames):
            if f in RULE_FILES and not os.path.islink(os.path.join(dirpath, f)):
                out.append(f if rel_dir == "." else rel_dir.replace(os.sep, "/") + "/" + f)
    return out


def _claude_dir(root: Path) -> list:
    """Namen in .claude/ (nur Namen, kein Inhalt)."""
    base = root / ".claude"
    if not base.is_dir() or base.is_symlink():
        return []
    out = []
    for dirpath, dirnames, filenames in os.walk(base):
        dirnames[:] = sorted(d for d in dirnames if not os.path.islink(os.path.join(dirpath, d)))
        rel_dir = os.path.relpath(dirpath, root).replace(os.sep, "/")
        for name in sorted(filenames):
            out.append(rel_dir + "/" + name)
            if len(out) >= CLAUDE_DIR_MAX:
                return out
    return out


def _templates(root: Path, template_dir: str) -> list:
    if not template_dir:
        return []
    d = root / template_dir
    if not d.is_dir() or d.is_symlink():
        return []
    names = sorted(p.name for p in d.iterdir() if p.is_file() and not p.name.startswith(".") and not p.is_symlink())
    return names[:TEMPLATES_MAX]


def _read_rules(root: Path, files: list) -> tuple:
    """Text der Anweisungsdateien (oberste zuerst), zusammen höchstens RULES_MAX Zeichen."""
    parts, left, cut = [], RULES_MAX, False
    for rel in sorted(files, key=lambda r: (r.count("/"), r.casefold())):
        if left <= 0:
            cut = True
            break
        try:
            text = (root / rel).read_text(encoding="utf-8", errors="replace")
        except OSError:
            continue
        if len(text) > left:
            text, cut = text[:left], True
        parts.append((rel, text))
        left -= len(text)
    return parts, cut


def collect(root, vault, db, mode: str, graph=None, today=None) -> dict:
    """Überblick über den Tresor, nur lesend und ohne Notiztexte."""
    from datetime import date
    if mode not in MODES:
        raise ValueError("Unbekannte Art des Prompts.")
    root = Path(root)
    exclude = config.effective_exclude(vault)
    scan = scan_vault(root, exclude)
    folders = _folders(root, exclude, scan.notes)
    rules = _rule_files(root, exclude)
    g = graph if isinstance(graph, dict) else {}
    tags: dict = {}
    for n in g.get("nodes", []):
        for t in n.get("tags", []):
            tags[t] = tags.get(t, 0) + 1
    top = sorted(tags.items(), key=lambda x: (-x[1], x[0].casefold(), x[0]))[:TOP_TAGS]
    clusters = sorted(((c.get("label", ""), c.get("count", 0)) for c in g.get("clusters", []) if not c.get("center")),
                      key=lambda x: (-x[1], x[0].casefold()))
    stats = g.get("stats", {})
    try:
        lists = care.all_lists(db, vault, today or date.today())
        empty, dupes = lists["empty"]["count"], lists["duplicates"]["count"]
    except Exception:  # noch nicht eingelesen: ohne Pflege-Zahlen
        empty = dupes = None
    settings = {"inbox_dir": vault.inbox_dir, "plan_dir": vault.plan_dir, "project_dir": vault.project_dir,
                "template_dir": vault.template_dir, "comment_dir": vault.comment_dir,
                "daily_dir": vault.daily_dir or vault.inbox_dir}
    out = {
        "mode": mode, "name": vault.name, "notes": len(scan.notes), "assets": len(scan.assets),
        "folders": folders[:MAX_FOLDERS], "folders_total": len(folders),
        "rule_files": rules, "claude_dir": _claude_dir(root),
        "templates": _templates(root, vault.template_dir), "tags": top, "clusters": clusters[:40],
        "care": {"empty": empty, "broken": stats.get("broken"), "duplicates": dupes,
                 "orphans": sum(1 for n in g.get("nodes", []) if n.get("in") == 0) if g else None},
        "settings": settings, "rules_text": [], "rules_cut": False,
    }
    if mode == "followup":
        out["rules_text"], out["rules_cut"] = _read_rules(root, [r for r in rules])
    return out


_LABELS = (("inbox_dir", "Posteingang (Schnellerfassung)"), ("daily_dir", "Tagesnotizen"),
           ("plan_dir", "Vorplanung"), ("project_dir", "Projekte"), ("template_dir", "Vorlagen"),
           ("comment_dir", "Kommentare der App (wird nicht eingelesen)"))


def _task(mode: str) -> list:
    if mode == "first":
        aim = ("Hilf mir, diesen Tresor für die Arbeit mit dir und mit der App „The Brain 2.0“ einzurichten. "
               "Er ist neu oder noch unaufgeräumt.")
    else:
        aim = ("Prüfe die vorhandenen Anweisungen für diesen Tresor und schlage Verbesserungen vor. "
               "Die Struktur besteht schon.")
    return [
        "# Auftrag: Tresor einrichten" if mode == "first" else "# Auftrag: Tresor nachjustieren",
        "",
        aim,
        "",
        "So gehst du vor:",
        "1. Sieh dir die Struktur an. Nur lesen. Du darfst einzelne Dateien öffnen, wenn ich es dir erlaube.",
        "2. Mach Vorschläge als nummerierte Liste in vier Gruppen:",
        "   A. Anweisungen für den Tresor (CLAUDE.md bzw. AGENTS.md: Aufbau, Regeln, Schreibweise)",
        "   B. Ordner und Vorlagen",
        "   C. Eigene Arbeitsordner und Skills für dich (.claude/)",
        "   D. Einstellungen für The Brain (nur die Werte nennen, ich trage sie selbst in der App ein)",
        "3. Begründe jeden Vorschlag in ein bis zwei Sätzen.",
        "4. Lege nichts an und ändere nichts, bevor ich den einzelnen Punkt bestätigt habe. Frag Punkt für Punkt.",
        "5. Lösche nichts und verschiebe nichts.",
        "6. Halte die Grundsätze der App ein: Markdown-Dateien sind die einzige Wahrheit. Abgeleitete Dateien "
        "(Katalog, Landkarte) bearbeitest du nie von Hand. Keine Zugangsdaten, Passwörter oder Schlüssel in Dateien.",
        "",
    ]


def build(c: dict, mode: str, intent: str = "") -> dict:
    """Fertiger Prompt aus dem Überblick. Ergebnis: {prompt, chars, cut}."""
    if mode not in MODES:
        raise ValueError("Unbekannte Art des Prompts.")
    intent = " ".join(str(intent or "").split())[:INTENT_MAX] if intent else ""
    head = _task(mode)
    if intent:
        head += ["## Was ich vorhabe", "", intent, ""]
    info = ["## Überblick über den Tresor (von der App gesammelt, ohne Notiztexte)", "",
            f"- Name: {c['name']}", f"- Notizen: {c['notes']}, Anhänge: {c['assets']}", ""]
    info += ["### Ordner der App (Einstellungen)", ""]
    for key, label in _LABELS:
        val = c["settings"].get(key) or ""
        info.append(f"- {label}: {val if val else '(nicht gesetzt)'}")
    info.append("")
    care_rows = [("leere Notizen", c["care"].get("empty")), ("Verweise ins Leere", c["care"].get("broken")),
                 ("doppelte Titel", c["care"].get("duplicates")), ("ohne Rückverweis", c["care"].get("orphans"))]
    care_rows = [f"{k}: {v}" for k, v in care_rows if v is not None]
    if care_rows:
        info += ["### Pflege-Zahlen", "", "- " + ", ".join(care_rows), ""]
    info += ["### Anweisungsdateien", ""]
    info += [f"- {r}" for r in c["rule_files"]] or ["- keine CLAUDE.md oder AGENTS.md gefunden"]
    info.append("")
    if c["claude_dir"]:
        info += ["### Inhalt von .claude/ (nur Namen)", ""] + [f"- {n}" for n in c["claude_dir"]] + [""]
    if c["templates"]:
        info += ["### Vorlagen", ""] + [f"- {n}" for n in c["templates"]] + [""]
    if c["clusters"]:
        info += ["### Bereiche (Gruppen in der Wolke, mit Zahl der Notizen)", ""]
        info += [f"- {label}: {n}" for label, n in c["clusters"]] + [""]
    if c["tags"]:
        info += ["### Häufigste Tags", "", "- " + ", ".join(f"#{t} ({n})" for t, n in c["tags"]), ""]
    rules = []
    if mode == "followup" and c["rules_text"]:
        rules = ["## Vorhandene Anweisungen (Text)", ""]
        for rel, text in c["rules_text"]:
            rules += [f"### {rel}", "", "```markdown", text.rstrip(), "```", ""]
        if c["rules_cut"]:
            rules += ["(Gekürzt: Die Anweisungen sind länger. Lies die Dateien bei Bedarf selbst.)", ""]
    tree = ["### Ordnerbaum (bis Tiefe 3, Zahl der Notizen samt Unterordnern)", ""]
    tree += [("  " * f.count("/")) + f"- {f.rsplit('/', 1)[-1]}/ ({n})" for f, n in c["folders"]]
    if c["folders_total"] > len(c["folders"]):
        tree.append(f"(Nur die ersten {len(c['folders'])} von {c['folders_total']} Ordnern.)")
    tree.append("")
    end = ["Fang mit Schritt 1 an und melde dich dann mit deinen Vorschlägen in den Gruppen A bis D."]
    parts = [head, info, tree, rules, end]
    text = "\n".join(sum(parts, []))
    cut = False
    if len(text) > PROMPT_LIMIT:
        cut = True
        note = ["(Gekürzt: Der Überblick war zu lang für den Prompt. Sieh dir die Ordner bei Bedarf selbst an.)", ""]
        # erst den Baum kürzen, dann die Anweisungstexte
        while len("\n".join(sum([head, info, tree, note, rules, end], []))) > PROMPT_LIMIT and len(tree) > 3:
            tree = tree[:max(3, len(tree) - max(10, len(tree) // 4))]
        while len("\n".join(sum([head, info, tree, note, rules, end], []))) > PROMPT_LIMIT and len(rules) > 2:
            rules = rules[:-1]
        text = "\n".join(sum([head, info, tree, note, rules, end], []))[:PROMPT_LIMIT]
    return {"prompt": text, "chars": len(text), "cut": cut}


# --- Letzter Prompt (K7): in den App-Daten je Tresor -------------------------------------------
def _last_path(home, vid: str) -> Path:
    return Path(home) / "vaults" / vid / LAST_FILE


def save_last(home, vid: str, prompt: str, mode: str) -> None:
    if not isinstance(prompt, str) or not prompt.strip() or len(prompt) > PROMPT_LIMIT * 2 or mode not in MODES:
        raise ValueError("Der Prompt ist leer oder zu lang.")
    p = _last_path(home, vid)
    p.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=p.parent, prefix=".einrichtung-", suffix=".tmp")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            json.dump({"prompt": prompt, "mode": mode}, f, ensure_ascii=False)
        os.chmod(tmp, 0o600)
        os.replace(tmp, p)
    except BaseException:
        if os.path.exists(tmp):
            os.unlink(tmp)
        raise


def load_last(home, vid: str) -> dict:
    try:
        data = json.loads(_last_path(home, vid).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    if not isinstance(data, dict) or not isinstance(data.get("prompt"), str) or data.get("mode") not in MODES:
        return {}
    return {"prompt": data["prompt"], "mode": data["mode"]}
