# The Brain 2.0 – Stufe 8b: Pflege schärfen, Aufnahmeregel, Wissenszuwachs, Satelliten – Umsetzungsplan

**Stand:** 03.12.2026, Thread „Stufe 8b planen und über Nacht bauen“. Sven hat um 23:23 Uhr auf der Entscheidungskarte „Alles, auch 3 und 4“ gewählt und den Bau ohne weitere Rückfragen freigegeben. Morgen früh macht er nur Commit/Upload: Draft-PR, Tests grün, Version 0.9.0, Bericht `stufe-8b-bericht.md` mit Abnahmeliste. Kein Merge, kein Tag.

**Ziel:** Die Pflege meldet nur noch Sinnvolles (keine Gebrauchsdateien, eigene Pflege-Ausschlüsse, ausblendbare Funde) und prüft mehr (dünne Hauptseiten, fehlende Seiten, tote Quellen, nicht nachgeführtes Projektwissen). Verwaiste Kommentare lassen sich aufräumen. Die Aufnahmeregel des Tresors begleitet das Einarbeiten. Der Überblick zeigt, was heute dazukam, und Skills/MCP-Server kreisen als Mini-Satelliten um die Mitte.

**Grundsätze (unverändert):** Python-Kern nur Standardbibliothek, Web ohne Build-Schritt, nichts auf AI_OS zuschneiden (alle Namen und Regeln einstellbar, mit sinnvollen Vorgaben), Prüfungen lesen nur, Tests unabhängig von Datum/Uhrzeit (Datum kommt als Parameter).

## Umfang (Svens Stufe-8-Sammlung + Zusatz)

| Nr. | Punkt | Umsetzung |
|---|---|---|
| 7 | Verwaiste Kommentare | Beim Löschen: Haken „Offene Kommentare dazu verwerfen“ (Standard an), Zurücknehmen öffnet sie wieder. In der Kommentarliste bei „Notiz fehlt“: Knopf „Alle verwerfen“. Gelöscht wird nie eine Kommentar-Datei. |
| 8 | Gebrauchsdateien | Neue Einstellung „Gebrauchsdateien“ (Vorgabe: CLAUDE.md, AGENTS.md, GEMINI.md, STATUS.md, README.md, UEBERGABE.md, ENTSCHEIDUNGEN.md, IDEEN.md). Sie bleiben durchsuchbar, erscheinen aber in keiner Pflege-Liste und lassen sich über die Löschliste nicht löschen („geschützt“). |
| 8 | Nur aus der Pflege ausblenden | Neue Liste „Pflege-Ausschlüsse“ neben den Ausschlüssen, gleiche Schreibweise (`/raw/`, `raw/`, Muster). Betroffenes bleibt in Suche, Karte, Sicherung. |
| 9 | Aufnahmeregel | Einstellung „Überschrift der Aufnahmeregel“ (Vorgabe „Was ins Brain gehört“, leer = aus). Die App sucht den Abschnitt in der nächstgelegenen CLAUDE.md/AGENTS.md über der Zielnotiz, zeigt ihn beim Einarbeiten und bei der Schnellerfassung aufklappbar an und gibt ihn der KI mit. Die KI meldet zusätzlich „passt nicht ins Brain, weil …“ (Hinweis, kein Verbot). |
| 9 | Rückfluss von Projektwissen | Pflege-Liste „Projektwissen nicht nachgeführt“: je Projektordner mit Statusdatei (Einstellung, Vorgabe STATUS.md) prüft die App, ob eine Brain-Seite außerhalb des Projektordners darauf verweist bzw. den Projektnamen als Titel trägt, und ob die Statusdatei mehr als einen Tag neuer ist als diese Seiten. |
| 10 | Dünne Hauptseiten | Wenig Text (Vorgabe < 400 Zeichen) bei vielen Rückverweisen (Vorgabe ≥ 5). Beides einstellbar. |
| 10 | Fehlende Seiten | Verweisziele ohne Notiz, auf die mindestens N verschiedene Notizen zeigen (Vorgabe 3). Das deterministische Gegenstück zu „Person/Ding ohne eigene Seite“. |
| 10 | Tote Quellenangaben | Kopf-Feld „quellen“ (einstellbar, leer = aus): Einträge, die wie Pfade aussehen (mit „/“ oder Dateiendung, ohne „://“ und ohne „xyz#123“), werden vom Ordner der Notiz aufwärts bis zur Tresor-Wurzel gesucht. Fehlt die Datei überall: tot. |
| a | Funde ausblenden | Jeder Pflege-Fund hat „Ausblenden“; gemerkt in den App-Daten (ui-state.json, je Tresor), „N ausgeblendet · wieder zeigen“ je Liste. Zahlen in Pflege und Überblick ohne Ausgeblendete. |
| b | Quellen anklickbar | Im Leser zeigt der Kopfbereich die Quellen als Verweise: Notiz öffnen, Datei öffnen oder als „fehlt“ markiert. |
| 3 | Wissenszuwachs | Beim Einlesen merkt sich die App je Tresor in den App-Daten (`growth.json`), wann sie eine Notiz zum ersten Mal sah, und Tageszahlen (Notizen, Wörter, Verweise). Überblick/Wolke: Tafel „Heute“ (neu, geändert, Wörter-Zuwachs, Verlauf nach Stunden, 14 Tage als Balken) und auf Wunsch leuchten heute neue (gold) und geänderte (Ring) Notizen. Erster Lauf = Ausgangsstand, zählt nicht als neu. |
| 4 | Satelliten | Skills und MCP-Server als kleine Satelliten auf dem feinen Ring um die Tresor-Mitte (dreht sich langsam, wenn Bewegung an). Quellen nur lesend: `<Tresor>/.claude/skills/*/SKILL.md`, `~/.claude/skills/*/SKILL.md`, `<Tresor>/.mcp.json`, `~/.claude.json` (allgemein und für diesen Tresor), Konfiguration der Claude-App. Gelesen werden nur Namen und Beschreibungen, nie Befehle, Argumente oder Umgebungsvariablen. Hover/Klick zeigt Name, Art, Herkunft. Ein-/Ausschalter unter Darstellung. |

## Technik

- `config.VaultConfig` neu: `usage_files`, `care_exclude`, `care_thin_chars` (50–5000), `care_thin_mentions` (2–100), `care_missing_min` (2–50), `care_sources_field` (leer = aus), `intake_heading` (leer = aus), `status_file` (leer = aus). Alte vaults.json laden mit Vorgaben.
- `care.py`: Filter (Gebrauchsdateien + Pflege-Ausschlüsse) für alle Listen; neue Prüfungen `thin`, `missing_pages`, `dead_sources(root)`, `flow`. `api._care_lists` filtert vor dem Kürzen.
- `state.py`: `care_hidden` je Tresor (höchstens 2000), `appearance.today`, `appearance.satellites`.
- `comments.py`: `dismiss_open(root, dir, note_rel, now)` / `reopen(...)`; API `comments/orphan` nur für fehlende Notizen.
- `trash.py`: Gebrauchsdateien „geschützt“; `dismiss_comments`; Zurücknehmen öffnet sie wieder.
- `entry.py`: Aufnahmeregel finden (`intake_section`), im Auftrag mitgeben, Schema um optionales `aufnahme` erweitert.
- `growth.py` (neu), `satellites.py` (neu); API `growth`, `satellites`.
- Oberfläche: care.js, comments.js, app.js (Löschdialog, Leser-Quellen, Einarbeiten/Schnellerfassung), overview.js (Tafel „Heute“, Leuchten, Satelliten), Einstellungen.
- Hilfe (`hilfe.html`) und README-Funktionsliste ergänzen, Version 0.9.0.

## Nicht in Stufe 8b
- Freitext-Erkennung von Personen/Dingen ohne Verweis (nur Verweisziele).
- Satelliten anklicken öffnet/ändert nichts außer der Infotafel; keine Verwaltung von Skills/MCP.
- Automatisches Nachführen von Brain-Seiten (nur Meldung).

## Abnahme (Kurzfassung, Langfassung im Bericht)
Gebrauchsdateien nicht mehr unter „leer“; `raw/` als Pflege-Ausschluss; neue Listen plausibel; Fund ausblenden/zeigen; verwaisten Kommentar verwerfen; Löschen mit verworfenen Kommentaren und Zurücknehmen; Aufnahmeregel beim Einarbeiten sichtbar; Quellen im Leser klickbar; Tafel „Heute“ nach einer Änderung; Satelliten sichtbar mit echten Skills/MCP-Servern.
