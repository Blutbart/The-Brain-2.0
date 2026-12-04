"""Neues Wissensgebiet: ein weiteres Second Brain im Tresor anlegen oder einen vorhandenen Ordner ergänzen.

Ein Wissensgebiet ist ein Ordner nach dem LLM-Wiki-Prinzip: `raw/` für Originale, `wiki/` für das Wissen, das die KI
pflegt (start.md, index.md, log.md, meine-arbeitsregeln.md, Bereiche), dazu AGENTS.md mit den Regeln und eine
CLAUDE.md, die nur `@AGENTS.md` enthält.

Wie beim Einrichtungs-Assistenten: erst Vorschau, geschrieben wird erst nach „Anlegen“. Vorhandenes wird nie
überschrieben, nur Fehlendes ergänzt. Geschrieben wird nur über vaultwrite (innerhalb des Tresors, exklusiv).
Das Datum kommt als Parameter (Tests hängen nicht von der Uhr ab).
"""
import os
import re
import unicodedata
from datetime import date
from pathlib import Path

from . import config
from . import vaultwrite as vw

KINDS = ("privat", "dienstlich", "allgemein")
PURPOSE_MAX = 300
AREAS_MAX = 12
AGENTS_MAX = 100_000
DEFAULT_INTAKE = "Was ins Brain gehört"
FIND_DEPTH = 3       # so tief sucht die Übersicht nach vorhandenen Wissensgebieten
FIND_MAX = 50

_UMLAUTE = {"ä": "ae", "ö": "oe", "ü": "ue", "ß": "ss"}


def area_slug(name: str) -> str:
    """Bereichsname → Ordnername im Wiki: klein, mit Bindestrichen, ohne Umlaute."""
    s = unicodedata.normalize("NFC", name).casefold()
    for k, v in _UMLAUTE.items():
        s = s.replace(k, v)
    return re.sub(r"[^a-z0-9]+", "-", s).strip("-")


def _check_areas(areas) -> list:
    if areas is None:
        return []
    if isinstance(areas, str):
        areas = areas.split(",")
    if not isinstance(areas, list) or not all(isinstance(a, str) for a in areas):
        raise ValueError("Bereiche bitte als Liste von Namen angeben.")
    out = []
    for a in areas:
        name = " ".join(unicodedata.normalize("NFC", a).split())
        if not name:
            continue
        slug = area_slug(name)
        if not slug:
            raise ValueError(f"Aus dem Bereich „{name}“ lässt sich kein Ordnername bilden.")
        if slug in ("quellen", "archiv"):
            continue  # gibt es immer
        if slug not in [s for _, s in out]:
            out.append((name, slug))
    if len(out) > AREAS_MAX:
        raise ValueError(f"Höchstens {AREAS_MAX} Bereiche. Weitere legt die KI bei Bedarf selbst an.")
    return out


def _kind_rules(kind: str) -> tuple:
    """(Regel 5, Regel 6a) je Art des Wissensgebiets."""
    if kind == "dienstlich":
        r5 = ("**Was hineinkommt, bestimme ich:** Dieses Wissensgebiet enthält nur Dienstliches. Privates bleibt "
              "draußen, auch wenn es in einem Original steht. Du sagst mir dann kurz, was du ausgelassen hast.")
        r6a = ("**Wissen über Personen:** Über Kolleginnen, Kollegen und Ansprechpartner trägst du nur Sachliches zur "
               "Zusammenarbeit ein (Rolle, Zuständigkeit, Erreichbarkeit, gemeinsame Vorgänge), keine Bewertungen und "
               "nichts Privates. Nur aus meinen eigenen Quellen (Originale, Notizen, Chats mit mir), nie aus Websuchen "
               "oder fremden Profilen. Besonders sensible Angaben (Gesundheit, Religion, politische Haltung) nie. Jede "
               "Angabe steht mit Quelle und Datum. Die Pflege meldet alte Angaben, ich entscheide, ob sie bleiben.")
    elif kind == "privat":
        r5 = ("**Was hineinkommt, bestimme ich:** Dieses Wissensgebiet enthält nur Privates. Dienstliches bleibt "
              "draußen, auch wenn es in einem Original steht. Du sagst mir dann kurz, was du ausgelassen hast.")
        r6a = ("**Wissen über Personen:** Über andere Menschen trägst du nur ein, was aus meinen eigenen Quellen stammt "
               "(Originale, Notizen, Chats mit mir), nie aus Websuchen oder fremden Profilen. Besonders sensible Angaben "
               "(Gesundheit, Religion, politische Haltung) nur, wenn ich es ausdrücklich will. Jede Angabe steht mit "
               "Quelle und Datum. Die Pflege meldet alte Angaben, ich entscheide, ob sie bleiben. Dienstliches über "
               "Kolleginnen und Kollegen gehört nicht hierher.")
    else:
        r5 = ("**Was hineinkommt, bestimme ich:** Hier kommt nur hinein, was zum Zweck dieses Wissensgebiets passt. "
              "Passt etwas nicht, sagst du es mir kurz und lässt es draußen.")
        r6a = ("**Wissen über Personen:** Über andere Menschen trägst du nur ein, was aus meinen eigenen Quellen stammt "
               "(Originale, Notizen, Chats mit mir), nie aus Websuchen oder fremden Profilen. Besonders sensible Angaben "
               "(Gesundheit, Religion, politische Haltung) nur, wenn ich es ausdrücklich will. Jede Angabe steht mit "
               "Quelle und Datum. Die Pflege meldet alte Angaben, ich entscheide, ob sie bleiben.")
    return r5, r6a


def build_agents(title: str, purpose: str, kind: str, areas: list, intake_heading: str) -> str:
    r5, r6a = _kind_rules(kind)
    heading = intake_heading or DEFAULT_INTAKE
    area_lines = "".join(f"  - `{slug}/` – {name}\n" for name, slug in areas)
    zweck = purpose.strip() or "(Bitte in einem Satz ergänzen, worum es in diesem Wissensgebiet geht.)"
    return f"""# {title} – Regeln für die KI

Das ist ein Wissensgebiet nach Andrej Karpathys „LLM Wiki“: Originale liegen unverändert in `raw/`, das Wissen daraus pflegst du in `wiki/`. Du sprichst einfach und auf Deutsch (Originale dürfen in anderen Sprachen sein).

**Worum es geht:** {zweck}

## Aufbau

- `raw/` – Originale, sortiert nach Herkunft in Unterordnern. Was hier liegt, änderst du nie. Neues ablegen ist erlaubt.
- `wiki/` – das Wissen, das du pflegst. Direkt darin liegen nur diese vier Seiten:
  - `start.md` – Startseite, aktueller Stand, höchstens eine Bildschirmseite
  - `index.md` – Inhaltsverzeichnis, eine Überschrift je Bereich, jede Seite mit einer Zeile
  - `log.md` – Chronik, nur anhängen
  - `meine-arbeitsregeln.md` – wie ich arbeite und was ich dir beigebracht habe
- Bereiche in `wiki/` (nur eine Ordnerebene, keine Unterordner):
{area_lines}  - `quellen/` – eine Seite je Original oder Dokumentgruppe mit Zusammenfassung
  - `archiv/` – erledigte oder überholte Seiten

Einen neuen Bereich legst du nur an, wenn für eine Seite wirklich keiner passt.

**Seiten:** Eine Idee pro Seite, lieber viele kleine Seiten mit Verweisen als wenige lange. Dateinamen klein, mit Bindestrichen, ohne Umlaute. Jeder Dateiname kommt im ganzen Wiki nur einmal vor. Keine Seite heißt `claude.md` oder `agents.md`.

**Kopf jeder Seite:**

```
---
titel: <Titel>
typ: quelle | eintrag | thema | auswertung | entscheidung | uebersicht
erstellt: JJJJ-MM-TT
aktualisiert: JJJJ-MM-TT
quellen: ["raw/<datei>", "[[seitenname]]"]
tags: []
---
```

Danach: kurze Zusammenfassung, Inhalt, `## Verwandte Seiten`, `## Quellen`.

**Verweise** schreibst du als `[[seitenname]]` oder `[[seitenname|Text]]`, ohne Ordner davor.

**Log-Einträge:** `## [JJJJ-MM-TT] art | Titel` mit den Arten `neu` (Material eingearbeitet), `frage` (aus einer Antwort ist eine Seite entstanden), `aufräumen`, `regel` (Regeln geändert).

## {heading}

Nur Wissen, das zum Zweck dieses Wissensgebiets passt und das ich wieder brauche: Fakten, Entscheidungen, Abläufe, Fristen, Erfahrungen. Nicht hinein: allgemeines Wissen, das jede Suche oder KI neu liefert (Begriffserklärungen, Nachrichten, Produktübersichten), Einmal-Fragen und Chat-Mitschnitte als Ganzes. Aus einer Recherche oder einem Chat übernimmst du nur das Ergebnis, das mich betrifft, als kurzen Eintrag mit Datum auf der passenden Seite. Bist du unsicher, fragst du kurz: „Ins Brain oder nicht?“

## Die Regeln

1. **Erst die Startseite:** Bei Fragen zuerst `wiki/start.md` lesen, dann `wiki/index.md`, dann nur die Seiten, die zur Frage passen. In `raw/` nur nachsehen, wenn ich den genauen Wortlaut will oder das Wiki nicht reicht.
2. **Kurz antworten und die Fundstelle nennen.** Entsteht bei einer Antwort etwas, das ich wieder brauche (ein Vergleich, eine Auswertung, ein Plan), wird daraus eine eigene Wiki-Seite im passenden Bereich.
3. **Das Wiki pflegt sich selbst:** Erfährst du bei der Arbeit etwas Neues, trägst du es ohne Rückfrage ins Wiki ein, hältst Startseite, Index und Log aktuell und sagst mir am Ende in einem Satz, was du geändert hast. Verweise ins Leere, doppelte Titel und Seiten ohne Rückverweis meldest du nur, du löschst und verschiebst nichts.
3a. **Sammelseiten nachziehen:** Steht in einer Quelle etwas Dauerhaftes über etwas, das eine eigene Seite hat (Personen, Geräte, Verträge, Projekte), trägst du im selben Arbeitsgang einen kurzen Satz mit Datum und Verweis auch dort ein.
4. **Neues kommt über den Chat:** Gebe ich dir eine Datei oder einen Text, legst du das Original nach `raw/` in den passenden Unterordner und arbeitest es ins Wiki ein. Chat-Mitschnitte sind keine Originale für `raw/`: Du übernimmst nur das Wissen nach „{heading}“.
5. {r5}
6. **Voreinstellungen:** Passwörter, Zugangsdaten, PINs und API-Schlüssel übernimmst du nicht, du vermerkst nur, in welchem Original sie stehen. Inhalte gibst du ohne meinen Auftrag nicht nach außen.
6a. {r6a}
7. **Jede Aussage hat eine Quelle.** Widersprechen sich zwei Quellen, markierst du das offen, statt dich still für eine zu entscheiden. Ohne Quelle steht „ungeprüft“ dabei.
8. **Daten und Zahlen:** Daten rechnest du immer als konkretes Datum aus. Zahlen, die sich ändern, stehen immer mit Stand-Datum.
9. **Entscheidungen festhalten:** Jede größere Entscheidung bekommt eine eigene Seite mit Ausgangslage, Möglichkeiten und dem Vermerk „offen“ oder „entschieden“.
10. **Meine Regeln von selbst anwenden:** Was in `wiki/meine-arbeitsregeln.md` steht, wendest du ohne Aufforderung an. Korrigiere ich dich und gilt das über die eine Aufgabe hinaus, hältst du es dort mit Datum fest und ersetzt eine ältere Regel zum selben Thema.
11. **Nichts löschen:** Erledigte oder überholte Seiten verschiebst du nach `wiki/archiv/`, nimmst sie aus dem Index und vermerkst es im Log.
12. **Diese Regeln ändern:** Diese Datei änderst du nur, wenn ich es sage oder nach Rückfrage, und vermerkst es im Log. Die `CLAUDE.md` daneben enthält nur `@AGENTS.md` und bleibt unverändert.
"""


def _page(title: str, typ: str, today: str, body: str) -> str:
    return (f"---\ntitel: {title}\ntyp: {typ}\nerstellt: {today}\naktualisiert: {today}\nquellen: []\ntags: [{typ}]\n---\n\n"
            f"# {title}\n\n{body}")


def build_files(title: str, purpose: str, kind: str, areas: list, intake_heading: str, today: str,
                agents_md: str) -> dict:
    zweck = purpose.strip() or "Worum es hier geht, steht in `AGENTS.md`."
    index_areas = "".join(f"\n## {name}\n" for name, _ in areas)
    return {
        "AGENTS.md": agents_md,
        "CLAUDE.md": "@AGENTS.md\n",
        "wiki/start.md": _page("Start", "uebersicht", today,
                               f"{zweck}\n\n## Was ansteht\n- Noch nichts. Gib der KI ein erstes Original oder eine Notiz.\n\n"
                               "## Wichtige Seiten\n- Alles im Überblick: [[index]] · Chronik: [[log]] · "
                               "Wie ich arbeite: [[meine-arbeitsregeln]]\n"),
        "wiki/index.md": ("# Index\n\nInhaltsverzeichnis aller Wiki-Seiten, nach Bereichen. Jede Seite mit einer Zeile. "
                          "Seiten im Archiv stehen nicht hier.\n\n## Direkt in wiki/\n"
                          "- [[start]] – Startseite: aktueller Stand, was ansteht\n"
                          "- [[meine-arbeitsregeln]] – wie ich arbeite und was ich der KI beigebracht habe\n"
                          "- [[log]] – Chronik aller Änderungen\n"
                          f"{index_areas}\n## Quellen\n"),
        "wiki/log.md": (f"# Log\n\nChronologisches, nur anhängbares Protokoll. Format siehe `AGENTS.md`.\n\n"
                        f"## [{today}] regel | Wissensgebiet „{title}“ angelegt\n"
                        "- Grundgerüst von The Brain 2.0 angelegt (AGENTS.md, Startseite, Index, Log).\n"),
        "wiki/meine-arbeitsregeln.md": _page("Meine Arbeitsregeln", "uebersicht", today,
                                             "Was ich der KI beigebracht habe. Jede Regel mit Datum, neue ersetzen ältere "
                                             "zum selben Thema.\n\n- Noch keine.\n"),
    }


def _norm_rel(rel) -> str:
    if rel is None:
        return ""
    if not isinstance(rel, str):
        raise ValueError("Ungültiger Ordner.")
    rel = rel.strip().strip("/")
    return vw.check_rel(rel) if rel else ""


def _plan(v, body: dict, today: str) -> dict:
    if not isinstance(body, dict):
        raise ValueError("Ungültige Anfrage.")
    root = Path(v.path)
    if not root.is_dir():
        raise FileNotFoundError(f"Tresor-Ordner nicht gefunden: {root}")
    mode = body.get("mode")
    kind = body.get("kind") or "allgemein"
    if kind not in KINDS:
        raise ValueError("Unbekannte Art.")
    purpose = body.get("purpose") or ""
    if not isinstance(purpose, str) or len(purpose) > PURPOSE_MAX:
        raise ValueError(f"Der Zweck darf höchstens {PURPOSE_MAX} Zeichen haben.")
    purpose = " ".join(purpose.split())
    areas = _check_areas(body.get("areas"))
    if mode == "new":
        parent = _norm_rel(body.get("parent"))
        name = body.get("name")
        if not isinstance(name, str) or not name.strip():
            raise ValueError("Bitte einen Namen eingeben.")
        name = " ".join(unicodedata.normalize("NFC", name).split())
        if name != vw.safe_stem(name, fallback="") or name.startswith("."):
            raise ValueError("Der Name darf keine Zeichen wie / \\ : * ? \" < > | # ^ [ ] enthalten und nicht mit einem Punkt beginnen.")
        if parent and not (root / parent).is_dir():
            raise FileNotFoundError(f"Ordner „{parent}“ gibt es im Tresor nicht.")
        rel = f"{parent}/{name}" if parent else name
        rel = vw.check_rel(rel)
        base = root / parent if parent else root
        low = name.casefold()
        if any(p.name.casefold() == low for p in base.iterdir()):
            raise FileExistsError(f"„{rel}“ gibt es schon. Bitte einen anderen Namen wählen oder „Vorhandenen Ordner ergänzen“.")
        title = name
    elif mode == "existing":
        rel = _norm_rel(body.get("folder"))
        if not rel:
            raise ValueError("Bitte einen Ordner im Tresor wählen (nicht die Tresor-Wurzel).")
        if not (root / rel).is_dir() or (root / rel).is_symlink():
            raise FileNotFoundError(f"Ordner „{rel}“ gibt es im Tresor nicht.")
        title = rel.rsplit("/", 1)[-1]
    else:
        raise ValueError("Ungültiger Weg.")
    t = body.get("title")
    if isinstance(t, str) and t.strip():
        title = " ".join(t.split())[:120]
    agents_md = body.get("agents_md")
    if agents_md is None:
        agents_md = build_agents(title, purpose, kind, areas, v.intake_heading)
    if not isinstance(agents_md, str) or len(agents_md) > AGENTS_MAX:
        raise ValueError("Die AGENTS.md ist zu lang.")
    target = root / rel
    folders = ["raw", "wiki"] + [f"wiki/{s}" for _, s in areas] + ["wiki/quellen", "wiki/archiv"]
    items = [{"path": f, "kind": "folder", "exists": (target / f).is_dir()} for f in folders]
    files = build_files(title, purpose, kind, areas, v.intake_heading, today, agents_md)
    for f, content in files.items():
        items.append({"path": f, "kind": "file", "exists": (target / f).exists(), "content": content})
    care_rule = f"/{rel}/raw/"
    care_covered = "raw/" in v.care_exclude or care_rule in v.care_exclude
    return {"mode": mode, "rel": rel, "title": title, "kind": kind, "new_root": mode == "new", "items": items,
            "agents_md": agents_md, "care_rule": care_rule, "care_covered": care_covered,
            "start_id": f"{rel}/wiki/start"}


def preview(v, body: dict, today: "date | None" = None) -> dict:
    pv = _plan(v, body, (today or date.today()).isoformat())
    for it in pv["items"]:
        it.pop("content", None)
    return pv


def apply(home, v, body: dict, today: "date | None" = None) -> dict:
    """Legt Fehlendes an. Optional: raw/ des neuen Gebiets aus der Pflege ausblenden (care_exclude)."""
    pv = _plan(v, body, (today or date.today()).isoformat())
    root = Path(v.path)
    rel = pv["rel"]
    if pv["new_root"]:
        os.mkdir(vw.target(root, rel))  # schlägt fehl, wenn es den Ordner inzwischen gibt
    created, kept = [], []
    for it in pv["items"]:
        full = f"{rel}/{it['path']}"
        if it["exists"]:
            kept.append(it["path"])
            continue
        if it["kind"] == "folder":
            vw.make_dirs(root, full)
        else:
            vw.make_dirs(root, os.path.dirname(full))
            try:
                vw.create_file(root, full, it["content"].encode("utf-8"))
            except FileExistsError:
                kept.append(it["path"])
                continue
        created.append(it["path"])
    care_added = False
    if body.get("hide_raw") and not pv["care_covered"]:
        config.update_vault(home, v.id, stage8b={"care_exclude": list(v.care_exclude) + [pv["care_rule"]]})
        care_added = True
    return {"rel": rel, "title": pv["title"], "created": created, "kept": kept, "care_added": care_added,
            "start_id": pv["start_id"]}


def find(v) -> list:
    """Vorhandene Wissensgebiete im Tresor: Ordner mit AGENTS.md oder CLAUDE.md und einem Unterordner wiki/.
    Liest nur Namen, keine Inhalte. Höchstens FIND_DEPTH Ebenen tief."""
    root = Path(v.path)
    out = []
    if not root.is_dir():
        return out

    def walk(d: Path, rel: str, depth: int):
        if len(out) >= FIND_MAX or depth > FIND_DEPTH:
            return
        try:
            entries = sorted(os.scandir(d), key=lambda e: e.name)
        except OSError:
            return
        names = {e.name for e in entries}
        if rel and "wiki" in names and (d / "wiki").is_dir() and ({"AGENTS.md", "CLAUDE.md"} & names):
            start = f"{rel}/wiki/start"
            out.append({"rel": rel, "name": rel.rsplit("/", 1)[-1],
                        "start_id": start if (d / "wiki" / "start.md").is_file() else "",
                        "rules": "AGENTS.md" if "AGENTS.md" in names else "CLAUDE.md"})
            return  # in einem Wissensgebiet nicht weitersuchen
        for e in entries:
            if e.name.startswith(".") or not e.is_dir(follow_symlinks=False):
                continue
            walk(Path(e.path), f"{rel}/{e.name}" if rel else e.name, depth + 1)

    walk(root, "", 0)
    for a in out:
        a["rel"] = unicodedata.normalize("NFC", a["rel"])
        a["name"] = unicodedata.normalize("NFC", a["name"])
    return out


def folders(v, depth: int = 2, limit: int = 400) -> list:
    """Ordner im Tresor (für die Auswahl), höchstens depth Ebenen, ohne versteckte und ohne Verknüpfungen."""
    root = Path(v.path)
    out = []

    def walk(d: Path, rel: str, level: int):
        if level > depth or len(out) >= limit:
            return
        try:
            entries = sorted(os.scandir(d), key=lambda e: e.name)
        except OSError:
            return
        for e in entries:
            if e.name.startswith(".") or not e.is_dir(follow_symlinks=False):
                continue
            r = unicodedata.normalize("NFC", f"{rel}/{e.name}" if rel else e.name)
            out.append(r)
            walk(Path(e.path), r, level + 1)

    if root.is_dir():
        walk(root, "", 1)
    return out[:limit]
