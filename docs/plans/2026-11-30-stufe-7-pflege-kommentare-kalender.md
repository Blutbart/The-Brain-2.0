# The Brain 2.0 – Stufe 7: Sauber bleiben (Pflege, Widersprüche, Kommentare) und Kalender – Umsetzungsplan

> **Für ausführende Agenten:** Pflicht-Skill: superpowers:executing-plans. Schritte nutzen Checkboxen (`- [ ]`). Für den API-Weg in Task 5 und 7 den Skill `claude-api` laden.

**Stand:** 30.11.2026, Thread „Stufe 7 planen“. Sven hat die Fragen 1–6 am 30.11.2026 mit „alles wie empfohlen, nehme den Kalender dazu und lasse die Mails weg“ beantwortet (Tabelle „Entscheidungen“). Die Vorschläge V1–V34 und K1–K9 hat Sven am 30.11.2026 alle bestätigt.

**Ziel:** The Brain hält den Tresor sauber, ohne selbst etwas ungefragt zu ändern. Die Strukturprüfung ohne KI findet mehr Probleme: doppelte Titel, fehlende Kopf-Felder, veraltete Seiten und offen markierte Widersprüche. Eine KI-Prüfung per Knopf vergleicht Notizen mit verwandten Notizen und meldet mögliche Widersprüche als Bericht. Sven markiert Stellen im Leser und kommentiert sie. Claude setzt Kommentare als Vorschlag um, Sven sieht Vorher/Nachher und übernimmt oder verwirft. Dazu kommen neun kleine Funktionen (K1–K9), darunter die heutigen Termine aus dem Kalender (nur lesen).

**Architektur:** Wie bisher: Python-Kern (nur Standardbibliothek), Web-Oberfläche ohne Build-Schritt, Swift-Hülle (eine Quelldatei, `swiftc`). Neu im Kern sind `care.py` (Strukturprüfung), `comments.py` (Kommentare: Datei, Verankerung, Status), `revise.py` (Kommentar umsetzen: Ersetzungen, Vorschlag, Übernehmen), `check.py` (KI-Prüfung: Kandidaten, Aufruf, Bericht) und `calendar.py` (Termine über die Hülle). Die Hülle bekommt `--calendar` (EventKit). Schreiben in den Tresor läuft weiter nur über `vaultwrite.py`.

**Grundlagen:**
- [Konzept](https://claude.ai/artifact/QtQXs5Nm6J9newZp6WyHnZ) (freigegeben 29.11.2026): „Kommentieren statt Bearbeiten“ mit Vorher/Nachher; Pflege mit Strukturprüfung ohne KI und KI-Prüfung auf Widersprüche per Knopf, nur für Geändertes, mit Kostenschätzung, als Bericht; Kommentare in einem zentralen Ordner pro Tresor; KI-Prüfung nur per Knopf. No-Go: Die App verändert Notizen ohne Svens Freigabe.
- Stand `main` = v0.6.0 (6dc1dc5), 489 Tests. Bericht und Abnahme Stufe 6: `stufe-6-bericht.md`, `stufe-6-abnahme.md`.
- Vorhanden und wiederverwendbar: Pflege-Kacheln im Überblick (`api._care_lists`: ins Leere, mehrdeutig, ohne Rückverweis, Anhänge), Vorher/Nachher (`entry.diff_lines`, Sicherungen), Vorschlag im Speicher mit Fingerabdruck (`entry.propose/accept`), Claude Code ohne Werkzeuge mit JSON-Schema (`claude_code.run_json`), API mit Schema (`claude_api.ask_json`), Hintergrund-Lauf (`runs.py`), Einzelsicherung (`backup.create_single`), Aufgaben abhaken (`vaultwrite.set_task_done`), Hilfsprogramm-Muster der Hülle (`--pdf-text`, `--image-text`).
- Befund AI_OS (nur gelesen, 30.11.2026): Beide AGENTS.md verlangen, Widersprüche offen zu markieren (Regel 7). Rund 15 Wiki-Seiten haben solche Abschnitte mit uneinheitlichen Überschriften („Offene Widersprüche“, „Offene Punkte und Widersprüche“, „Widersprüche (zu klären)“, „Unsichere Lesungen und Widersprüche“ …), manche nur mit „_Keine._“. Daraus folgt V5. Nichts davon wird fest in den Code geschrieben.

## Entscheidungen für Stufe 7 (von Sven, 30.11.2026)

| Nr. | Thema | Entscheidung |
|---|---|---|
| E1 | Umfang | Strukturprüfung erweitern, KI-Prüfung auf Widersprüche, Kommentare. Dazu kleine Funktionen K1–K9. Lokale Paperless-Kopie und Signieren erst später. |
| E2 | Kommentar umsetzen | Claude schlägt die geänderte Notiz vor (darf hier umformulieren, aber nur in dieser einen Notiz). Vorher/Nachher rot/grün, erst „Übernehmen“ schreibt. Zusätzlich „Als Auftrag im Hintergrund“ für Kommentare, die mehrere Notizen betreffen (Hintergrund-Lauf aus Stufe 6 mit Sicherung vorher). |
| E3 | Ablage der Kommentare | Als Markdown im Tresor, eigener Ordner (Standard `Kommentare`, einstellbar), wird nicht eingelesen. Erledigte Kommentare werden markiert, nie gelöscht. |
| E4 | Funde der KI-Prüfung | Die App wählt verwandte Notizen aus (Verweise, Cluster, ähnliche Wörter), Claude Code ohne Werkzeuge vergleicht. Wahl „Diese Notiz prüfen“ oder „Geändertes seit der letzten Prüfung“. Bericht mit beiden Textstellen, je Fund **„Als Kommentar übernehmen“** und **„Kein Widerspruch“** (gemerkt). Die KI schreibt nie selbst in eine Notiz. |
| E5 | Sammelseite Widersprüche | Die App sammelt alle Abschnitte, deren Überschrift ein Suchwort enthält (Standard „Widerspr“, je Tresor einstellbar). |
| E6 | Kalender und Mail | Kalender nur lesen als kleine Funktion K9 (Termine in der Tagesnotiz und in ⌘K). Mail ganz weglassen, auch keine Mail-Verweise. |
| E7 | Kleine Funktionen | K1–K9 alle. |
| E8 | Rahmen (weiter gültig) | Nichts auf AI_OS zuschneiden. Nur Standardbibliothek, kein Xcode. Tests unabhängig von Datum und Uhrzeit, kein Netz in Tests. Zugangsdaten nur im Schlüsselbund. Externe Dienste nur lesen. |

## Vorschläge (von Sven bestätigt am 30.11.2026)

### Strukturprüfung ohne KI

| Nr. | Frage | Vorschlag | Begründung |
|---|---|---|---|
| V1 | Was wird neu geprüft? | (a) **Doppelte Titel**: gleicher Titel (ohne Groß/Klein, NFC) in mehreren Notizen. (b) **Fehlende Kopf-Felder**: Pflichtfelder je Tresor (Einstellung, Standard leer = Prüfung aus). (c) **Veraltet**: Datumsfeld (Standard `aktualisiert`, einstellbar) älter als die Frist (Standard 12 Monate, 1–60). Notizen ohne das Feld zählen nicht als veraltet. (d) **Leere Notizen**: weniger als 20 Zeichen Text ohne Kopf. (e) **Offene Widersprüche** (V5). | Konzept „Strukturprüfung“: doppelte Titel, fehlende Kopf-Felder, veraltete Seiten, Widerspruchs-Abschnitte. |
| V2 | Woher kommen die Daten? | Der Indexer speichert je Notiz zusätzlich die Kopf-Felder (Name und kurzer Wert) und die Abschnitte mit Überschrift, Zeile und Text (höchstens 4 KB je Abschnitt) in der Suchdatenbank. Neue Schema-Version, beim ersten Start einmal neu einlesen. `care.py` rechnet daraus nur. „Heute“ kommt als Parameter. | Auslesen bleibt vom Anzeigen getrennt, Markdown bleibt die Wahrheit. |
| V3 | Wo sieht man es? | Im Überblick werden die Pflege-Kacheln um „doppelte Titel“, „Kopf-Felder fehlen“, „veraltet“, „leer“ und „Widersprüche“ ergänzt (nur angezeigt, wenn eingeschaltet bzw. größer als 0). Neue Seite **Pflege** (`#/pflege`, Seitenleiste und *Gehe zu → Pflege*): alle Prüfungen als aufklappbare Listen, oben die KI-Prüfung (V18) und die letzten Berichte. | Ein Ort für „Sauber bleiben“. |
| V4 | Einstellungen | Einstellungen → Tresor → **Pflege**: Pflichtfelder (Liste), Feld für „aktualisiert“ und Frist, Suchwort für Widerspruchs-Abschnitte, Ordner für Kommentare (V7). | Läuft mit jedem Tresor. |
| V5 | Sammelseite „Offene Widersprüche“ | Überschriften jeder Ebene, die das Suchwort enthalten (ohne Groß/Klein). Ein Abschnitt reicht bis zur nächsten Überschrift gleicher oder höherer Ebene. Leer oder nur „Keine“ / „_Keine._“ / „–“ zählt nicht. Die Seite zeigt je Notiz die Überschrift, die Listenpunkte (gekürzt) und einen Sprung zur Stelle. | Passt zu den uneinheitlichen Überschriften in AI_OS, ohne sie festzuschreiben. |
| V6 | Ändert die Prüfung etwas? | Nein. Von jeder Fundstelle führt „Kommentieren“ direkt in den Kommentar-Ablauf (V8). | Leitsatz: Der Mensch entscheidet. |

### Kommentare: Ablage und Setzen

| Nr. | Frage | Vorschlag | Begründung |
|---|---|---|---|
| V7 | Datei | Eine Datei je Notiz: `<Kommentare>/<Pfad der Notiz>` (gleicher Pfad wie die Notiz im Tresor, z. B. `Kommentare/wiki/projekte/x.md`). Kopf: `typ: kommentare`, `notiz: <Pfad>`. Je Kommentar ein Abschnitt (Beispiel unten). Der Ordner wird beim Einlesen, in der Suche, im Katalog, bei der Sicherung vor Läufen und beim automatischen Neueinlesen ausgelassen. Er wird beim ersten Kommentar angelegt. | E3. Lesbar für Mensch und Claude Code, Zuordnung auch ohne App erkennbar. |
| V8 | Kommentar setzen | Im Leser Text markieren. Über der Markierung erscheint „Kommentieren“, alternativ ⌥⌘M oder ein Rechtsklick. Es öffnet sich ein kleines Feld, ⌘↩ speichert. Ohne Markierung gilt der Kommentar für die ganze Notiz (Knopf „Kommentar“ im Notizkopf). Speichern schreibt sofort in die Kommentar-Datei (der Klick ist die Freigabe). Die Notiz selbst bleibt unverändert. | Konzept: markieren und kommentieren. |
| V9 | Verankerung | Der Renderer schreibt an jeden Block (Absatz, Listenpunkt, Überschrift, Tabellenzeile, Code-Block) `data-l="<Startzeile>"`. Gespeichert werden Zeile von–bis, das Zitat (markierter Text, höchstens 500 Zeichen) und je 40 Zeichen davor und danach. Ändert sich die Notiz, sucht der Kern das Zitat (Leerraum und Markdown-Zeichen `*_`~[]` ausgeblendet). Wird es mehrfach gefunden, gilt die Stelle, die der alten Zeile am nächsten liegt. Fehlt es ganz, heißt der Kommentar „losgelöst“: Er bleibt sichtbar und steht oben in der Notiz. | Robust gegen Änderungen, ohne Markierungen in die Notiz zu schreiben. |
| V10 | Status | `offen`, `erledigt <Datum>` oder `verworfen <Datum>`, sichtbar in der Überschrift des Abschnitts. Knöpfe am Kommentar: Bearbeiten, Erledigt, Verwerfen, Wieder öffnen. Gelöscht wird nie. | E3, Regel „nie löschen“. |
| V11 | Schreiben | Neu in `vaultwrite`: Schreiben ist nur im Kommentar-Ordner erlaubt, nur Dateien mit `typ: kommentare`, immer mit Fingerabdruck (eine Datei, die außerhalb der App geändert wurde, wird nicht überschrieben, sondern die App meldet „inzwischen geändert“ und lädt neu). Es gibt keine Einzelsicherung für Kommentar-Dateien, weil nichts gelöscht wird. | Gleiche Schutzregeln wie überall. |

Beispiel einer Kommentar-Datei:

```markdown
---
typ: kommentare
notiz: wiki/projekte/x.md
---

## 2026-11-30 17:12 · offen · k-7f3a
Stelle: Zeile 12–14
> Der Zustand „Klassifiziert“ gilt weiter.

Laut Folie entfällt der Zustand. Bitte als offenen Widerspruch markieren.
```

### Kommentare umsetzen (E2)

| Nr. | Frage | Vorschlag | Begründung |
|---|---|---|---|
| V12 | Wo? | Am einzelnen Kommentar „Umsetzen“, im Notizkopf „Kommentare umsetzen (N)“ für alle offenen Kommentare dieser Notiz in einem Durchgang. | Mehrere kleine Kommentare auf einmal sparen Zeit und Anfragen. |
| V13 | Was bekommt die KI? | Die Notiz mit Zeilennummern, die Kommentare mit Kennung, Stelle und Zitat, die Regeln des Tresors (nächste `CLAUDE.md`/`AGENTS.md` aufwärts, wie `entry.rules_for`) und den Titel der verlinkten Notizen (keine Inhalte). Obergrenzen wie beim Eintrag (Notiz 100 KB). | Gleiche Regeln wie Claude Code im Terminal. |
| V14 | Was liefert die KI? | Nur JSON: `{"aenderungen": [{"von_zeile": N, "bis_zeile": M, "text": "…"}], "erledigt": ["k-…"], "nicht_umgesetzt": [{"id": "k-…", "grund": "…"}], "hinweis": "…"}`. `von..bis` wird durch `text` ersetzt, `bis = von − 1` heißt einfügen, ein leerer `text` heißt löschen. Höchstens 10 Änderungen, keine Überschneidung. Der Kern prüft die Bereiche und setzt von unten nach oben ein. Zeilenenden und BOM bleiben. Den Kopfbereich darf die KI ändern (z. B. das Datum in `aktualisiert`), die Begrenzungen `---` müssen aber bleiben. Kommentar-Kennungen, die die App nicht kennt, werden ignoriert. | Umformulieren erlaubt, aber nachvollziehbar und begrenzt. |
| V15 | Aufruf | Claude Code wie beim Eintrag: `claude -p --output-format json --json-schema <Schema> --tools "" --no-session-persistence --permission-prompts none`, im Ordner der Notiz, Zeitlimit 180 s, „Abbrechen“. Wahlweise über die API (gleiche Einstellung wie „KI für Einträge“, in „KI für Einträge und Kommentare“ umbenannt). | Claude kann nichts selbst ändern, die App schreibt. |
| V16 | Vorher/Nachher und Übernehmen | Gegenüberstellung rot/grün mit wortgenauer Hervorhebung (K4), darunter der „hinweis“ und die nicht umgesetzten Kommentare mit Grund. Knöpfe **Übernehmen**, **Nochmal** (mit Zusatz-Hinweis an Claude), **Verwerfen**. Beim Übernehmen legt die App zuerst eine Einzelsicherung an, ersetzt die Datei dann mit `replace_file` und dem Fingerabdruck vom Zeitpunkt des Vorschlags und markiert anschließend die Kommentare aus „erledigt“ als erledigt. Der Vorschlag liegt 30 Minuten im Speicher, die Oberfläche schickt nur Kennung und Fingerabdruck (wie Stufe 6, V10). | No-Go „ohne Freigabe“ bleibt ausgeschlossen. |
| V17 | Als Auftrag im Hintergrund | Am Kommentar und im Notizkopf: „Als Auftrag im Hintergrund …“. Das öffnet das Übergabe-Fenster aus Stufe 6 mit einem fertigen Auftrag (Notiz, Kommentare, Hinweis „Setze die Kommentare nach den Regeln des Tresors um, auch in anderen betroffenen Notizen“), Stufe „Notizen bearbeiten“, Startordner = Tresor. Sicherung vorher wie gehabt. Nach dem Lauf bietet die Lauf-Seite „Kommentare als erledigt markieren“ an (nicht automatisch). | E2. Für Änderungen über mehrere Notizen, Index und Log. |

### KI-Prüfung auf Widersprüche (E4)

| Nr. | Frage | Vorschlag | Begründung |
|---|---|---|---|
| V18 | Start | Knopf im Notizkopf (Menü „…“) **„Auf Widersprüche prüfen“** und auf der Seite Pflege **„Geändertes prüfen (N Notizen)“**. „Geändert“ heißt: Inhalt (sha256 ohne Kopf) anders als bei der letzten Prüfung dieser Notiz oder noch nie geprüft. Höchstens 20 Notizen je Durchgang (einstellbar 5–100), die zuletzt geänderten zuerst. Vor dem Start erscheint eine Schätzung: Anzahl der Anfragen und ungefähre Zeichen. Bei der API zusätzlich ungefähre Kosten (Zeichen / 4 als Token, Preis des eingestellten Modells), bei Claude Code „läuft über dein Abo“. | Konzept: per Knopf, nur Geändertes, Kostenschätzung. |
| V19 | Welche Notizen werden verglichen? | Je geprüfter Notiz A bis zu 5 Partner: zuerst Notizen, auf die A verweist oder die auf A verweisen, dann Notizen im selben Cluster mit den meisten gemeinsamen seltenen Wörtern (FTS-Abfrage mit den 8 seltensten Wörtern aus Titel und Überschriften von A). Ausgelassen werden der Kommentar-Ordner, Notizen über 100 KB und Notizen mit `typ: vorplanung`. Höchstens 80 KB Text je Anfrage, längere Partner werden gekürzt. | Deterministisch, günstig, keine Werkzeuge für Claude nötig. |
| V20 | Aufruf | Claude Code ohne Werkzeuge mit JSON-Schema (wie V15) bzw. API. Systemtext: nur echte inhaltliche Widersprüche (Zahlen, Daten, Aussagen, Zustände), keine Stilfragen; bereits als Widerspruch markierte Stellen (V5) nicht noch einmal melden. Antwort: `{"funde": [{"a": {"zeile": N, "zitat": "…"}, "b": {"notiz": "<Pfad>", "zeile": N, "zitat": "…"}, "erklaerung": "…", "sicherheit": "hoch|mittel"}]}`, höchstens 5 Funde je Notiz. | Klarer Auftrag, prüfbare Antwort. |
| V21 | Prüfung der Antwort | Der Kern behält nur Funde, deren beide Zitate wirklich in der jeweiligen Notiz stehen (gleiche Normalisierung wie V9) und deren Partner zu den mitgeschickten gehört. Verworfene Funde werden im Bericht nur gezählt („2 Funde ohne Beleg verworfen“). | Erfundene Stellen kommen nicht in den Bericht. |
| V22 | Ablauf | Die Prüfung läuft im Hintergrund des Kerns, immer nur eine zur Zeit, unabhängig von Hintergrund-Läufen. Fortschritt „3 von 12“ auf der Seite Pflege und unten in der Seitenleiste, Abbrechen jederzeit. Eine fehlgeschlagene Notiz wird im Bericht genannt, die Prüfung läuft weiter. Hinweis bei Ende wie K8 aus Stufe 6 (Hüpfen, Marke, Mitteilung). | Ruhig, aber sichtbar. |
| V23 | Bericht | In den App-Daten `pruefungen/<Tresor>/<id>.json` (Ordner 0700, Dateien 0600), die letzten 20 bleiben. Nicht im Tresor. Seite `#/pruefung/<id>`: je Fund beide Zitate nebeneinander mit Notiztitel und Sprung zur Stelle, Erklärung und Sicherheit. Je Fund die Knöpfe **„Als Kommentar übernehmen“** (V24) und **„Kein Widerspruch“** (V25). | Der Bericht ist abgeleitet, Markdown bleibt die Wahrheit. |
| V24 | Als Kommentar übernehmen | Legt einen Kommentar an der Stelle in Notiz A an: „Möglicher Widerspruch zu [[B]] (Zeile N): ‚<Zitat B>‘. <Erklärung>. Bitte prüfen und nach den Regeln des Tresors behandeln.“ Danach wie jeder Kommentar (Umsetzen oder Hintergrund). Der Fund gilt im Bericht als übernommen. | E4: Funde laufen über die Kommentare, die KI schreibt nie selbst. |
| V25 | Kein Widerspruch | Die App merkt sich den Fund (Schlüssel aus beiden Pfaden und beiden normalisierten Zitaten) in den App-Daten des Tresors. Bei späteren Prüfungen wird er still ausgelassen. Auf der Seite Pflege gibt es „Ausgeblendete Funde (N)“ mit „wieder zeigen“. | Kein Nerven mit denselben Funden. |

### Kalender (K9, E6)

| Nr. | Frage | Vorschlag | Begründung |
|---|---|---|---|
| V26 | Lesen | Die Hülle bekommt `TheBrain --calendar --from <ISO> --to <ISO> [--calendars <Kennungen>]`, Ausgabe `{"status": "ok|denied|notDetermined", "events": [{"id", "title", "start", "end", "allDay", "calendar", "location"}], "calendars": [{"id", "title", "color"}]}`. Teilnehmer und Notizen der Termine werden nicht gelesen. Der Kern ruft das Hilfsprogramm wie bei `--pdf-text` auf. | Gleiches Muster wie PDF-Text und Texterkennung. |
| V27 | Erlaubnis | Einstellungen → **Kalender**: Schalter (Standard aus), Knopf „Zugriff erlauben“. Der Knopf schickt eine Nachricht an die Hülle, die `EKEventStore.requestFullAccessToEvents` aufruft (macOS 14+). Info.plist bekommt `NSCalendarsFullAccessUsageDescription` („The Brain zeigt deine Termine in der Tagesnotiz und in der Suche. Es ändert nichts im Kalender.“). Darunter die Liste der Kalender zum An- und Abwählen (gemerkt in `settings.json`, nur Kennungen). | macOS verlangt die Frage. Die App schreibt nie in den Kalender. |
| V28 | Tagesnotiz | Öffnet man die Tagesnotiz (Name `JJJJ-MM-TT.md`), zeigt der Leser oberhalb des Textes einen Kasten „Termine am <Datum>“: Uhrzeit, Titel, Ort und Farbe des Kalenders. Das ist nur eine Anzeige, die Datei bleibt unverändert. Knopf „Als Liste einfügen“: Die Termine werden über „Eintrag unten anhängen“ (Stufe 6, V4) als `- HH:MM Titel` angehängt, mit Einzelsicherung und erst nach dem Klick. | Termine sichtbar, Markdown nur auf Wunsch. |
| V29 | ⌘K | Gruppe „Termine“ nach den Notizen (höchstens 5, ab 3 Zeichen), Zeitraum 30 Tage zurück bis 90 Tage voraus. Der Kern hält die Termine im Speicher, nicht auf der Platte, und aktualisiert sie alle 15 Minuten und wenn das Fenster nach vorn kommt. Ein Klick zeigt die Tagesnotiz dieses Tages (falls vorhanden) mit dem Terminkasten, sonst eine kleine Termin-Ansicht mit „Im Kalender öffnen“. | Suchen ohne Kalender-Kopie auf der Platte. |
| V30 | Ohne Hülle oder ohne Erlaubnis | Die Kalender-Teile bleiben einfach weg. Die Anbindungen-Übersicht zeigt „Kalender: aus / erlaubt / nicht erlaubt (Systemeinstellungen → Datenschutz → Kalender)“. | Stört nie. |

### Sonstiges

| Nr. | Frage | Vorschlag | Begründung |
|---|---|---|---|
| V31 | Anbindungen-Übersicht | Kalender kommt dazu (V30). | Vollständiger Stand. |
| V32 | Menüs | *Bearbeiten → Kommentieren* (⌥⌘M), *Gehe zu → Pflege*, *Gehe zu → Kommentare*. | Auffindbar. |
| V33 | Version | 0.7.0. Den Tag pushst du selbst. | wie bisher |
| V34 | Übergänge | Sicherung vor Läufen, Suche, Katalog, Waisen, Aufgaben und Zuletzt geändert lassen den Kommentar-Ordner aus (V7). | Kommentare verfälschen keine Zahlen. |

### Kleine Funktionen

| Nr. | Funktion | Vorschlag |
|---|---|---|
| K1 | Aufgaben wieder öffnen | Auf der Seite Aufgaben (neuer Schalter „Erledigte zeigen“) und im Leser: Ein Klick auf ein abgehaktes Kästchen macht aus `[x]` (auch `[X]`) wieder `[ ]`. Wie `set_task_done`: nur in genau dieser Zeile, mit Fingerabdruck und Einzelsicherung (`vaultwrite.set_task_open`). Der Indexer merkt sich dafür auch die erledigten Aufgaben. |
| K2 | Kommentierte Stellen markiert | Im Leser sind offene Kommentar-Stellen gelb hinterlegt, ein Klick öffnet den Kommentar daneben. Im Notizkopf steht ein Zeichen mit der Zahl der offenen Kommentare. |
| K3 | Seite „Kommentare“ | `#/kommentare`: alle offenen Kommentare des Tresors nach Notiz gruppiert, Filter „offen / erledigt / alle“, Zahl der offenen in der Seitenleiste. Losgelöste Kommentare und Kommentare zu fehlenden Notizen werden extra gekennzeichnet. |
| K4 | Wortgenaue Hervorhebung | In jedem Vorher/Nachher (Kommentare, Eintrag, Sicherungen) werden innerhalb geänderter Zeilenpaare die geänderten Wörter kräftiger hervorgehoben (`difflib.SequenceMatcher` auf Wortebene, im Kern berechnet). |
| K5 | Zurücknehmen | Nach „Übernehmen“ (Kommentar, Eintrag) und nach dem Abhaken bzw. Öffnen einer Aufgabe erscheint 5 Minuten lang ein Hinweis „Übernommen · Zurücknehmen“. Die App holt die Einzelsicherung von vorher zurück, aber nur, wenn die Datei seitdem unverändert ist (Fingerabdruck). Markierte Kommentare werden dabei wieder offen. |
| K6 | Hinweis „veraltet“ | Im Notizkopf ein dezentes „aktualisiert vor 14 Monaten“, wenn das Feld aus V1 älter als die Frist ist. „Heute“ kommt aus der Uhr der Oberfläche, nicht aus der Datei. |
| K7 | Zielnotiz für den Posteingang | Beim Lesen einer Notiz im Posteingang zeigt der Kopf „Passt zu: …“ mit bis zu 3 Notizen außerhalb des Posteingangs (FTS mit den seltensten Wörtern der Notiz, lokal, ohne KI). Ein Klick öffnet „Eintrag einarbeiten“ in der Zielnotiz mit dem Text der Posteingangsnotiz (ohne Kopf, höchstens 10.000 Zeichen) vorausgefüllt. Die Posteingangsnotiz bleibt liegen, die App löscht und verschiebt nichts. |
| K8 | Bericht kopieren | Auf der Berichtsseite „Als Markdown kopieren“: Funde als Liste mit `[[Verweisen]]` und Zitaten, zum Einfügen in Claude oder eine Notiz. |
| K9 | Kalender | Siehe V26–V30. |

## Globale Vorgaben

- Python nur Standardbibliothek. Oberfläche ohne Fremdbibliotheken, ohne Build-Schritt, ohne eigenen Netzzugriff.
- Swift: weiter eine Quelldatei, gebaut mit `swiftc`, kein Xcode. EventKit ist Teil von macOS.
- Schreiben in den Tresor nur über `vaultwrite.py`, nur nach Klick, nie löschen. Neu erlaubt: Kommentar-Dateien im Kommentar-Ordner (V11), übernommene Kommentar-Umsetzung (V16, mit Einzelsicherung und Fingerabdruck), Aufgabe wieder öffnen (K1), Zurücknehmen (K5, nur bei unverändertem Fingerabdruck), Termine als Liste anhängen (V28).
- Die KI-Prüfung schreibt nie in den Tresor. Ihre Berichte liegen nur in den App-Daten.
- Kalenderdaten nie auf der Platte (nur im Speicher), nie im Protokoll.
- Zugangsdaten nie in Dateien, Protokollen, Fehlermeldungen oder Antworten an die Oberfläche.
- Tests hängen nicht von Uhrzeit oder Datum ab: „jetzt“ und „heute“ kommen als Parameter (Uhr-Objekt). Kein `sleep` zur Synchronisation, kein Netz in Tests. Claude Code läuft über das Ersatz-Skript `tests/fake_claude.py` (um feste Antworten für Umsetzen und Prüfen erweitern), der Kalender über ein Ersatz-Hilfsprogramm.
- Keine persönlichen Pfade, Namen, Adressen oder Regeln im Code, in Tests oder im Paket. Testdaten mit erfundenen Inhalten.
- Texte in Oberfläche, Meldungen und Commits auf Deutsch.
- Testbefehl: `python3 -m unittest discover -s tests -v`

## Prüfschwerpunkte

1. **Nur nach Freigabe:** Kommentar umsetzen schreibt erst bei „Übernehmen“, mit Sicherung vorher und Fingerabdruck. Ungültige Antworten der KI (Bereich außerhalb, Überschneidung, Kopf-Begrenzung zerstört, kein JSON, zu viele Änderungen) führen zu einer Meldung und nie zu einer Änderung. → Task 5.
2. **Kommentare verändern die Notiz nie:** Setzen, Bearbeiten und Status ändern nur die Kommentar-Datei. Die Notiz bleibt Byte für Byte gleich. → Task 3.
3. **Verankerung:** Ein Kommentar findet seine Stelle nach Änderungen oberhalb wieder, wird bei mehrfachem Zitat der nächsten Stelle zugeordnet und heißt „losgelöst“, wenn das Zitat fehlt. → Task 3.
4. **Keine erfundenen Funde:** Funde ohne wörtlich vorhandene Zitate erscheinen nicht. „Kein Widerspruch“ blendet denselben Fund dauerhaft aus. → Task 7.
5. **Prüfung schreibt nie in den Tresor**, läuft einzeln und ist abbrechbar. → Task 7.
6. **Kalender stört nie:** ohne Hülle, ohne Erlaubnis oder ausgeschaltet läuft alles normal, und nichts davon landet auf der Platte. → Task 10.
7. **Kommentar-Ordner bleibt draußen:** nicht in Suche, Katalog, Pflege-Zahlen, Sicherung vor Läufen. → Task 1, 3.

---

### Task 0: Plan ins Repo
- [ ] Plan nach `docs/plans/2026-11-30-stufe-7-pflege-kommentare-kalender.md`. Commit `"Plan für Stufe 7"`.

### Task 1: Index um Kopf-Felder und Abschnitte erweitern, Strukturprüfung im Kern
**Dateien:** `thebrain/note.py`, `thebrain/store.py`, `thebrain/indexer.py`, `thebrain/config.py`, neu `thebrain/care.py`, `thebrain/api.py`; Tests `tests/test_note.py`, `tests/test_store.py`, `tests/test_care.py`
- `parse_note` liefert zusätzlich `props` (Name → kurzer Text, höchstens 200 Zeichen) und `sections` (Ebene, Überschrift, Zeile, Text bis 4 KB), außerdem die erledigten Aufgaben (für K1).
- Store: Tabellen `props(note_id, key, value)`, `sections(note_id, level, heading, line, text)`, Spalte `done` in `tasks`. Neue Schema-Version, einmaliges Neueinlesen.
- `VaultConfig`: `care_required` (Liste), `care_updated_field` („aktualisiert“), `care_stale_months` (12), `care_conflict_word` („Widerspr“), `comment_dir` („Kommentare“), `check_max` (20). Prüfen in `update_vault`. Der Kommentar-Ordner ist immer zusätzlich ausgeschlossen (V7, V34).
- `care.py`: `duplicates(db)`, `missing_fields(db, required)`, `stale(db, field, months, today)`, `empty(db)`, `conflicts(db, word)`. Alle Funktionen sortiert und begrenzt (LIST_MAX).
- [ ] **Tests:** `test_props_and_sections_parsed`, `test_store_schema_bump_reindex`, `test_duplicates_casefold_nfc`, `test_missing_fields_off_when_empty`, `test_stale_with_fixed_today`, `test_stale_ignores_missing_field`, `test_conflict_sections_any_level`, `test_conflict_section_none_marker_ignored`, `test_comment_dir_excluded_from_index`.
- [ ] Commit `"Strukturprüfung im Kern: doppelte Titel, Kopf-Felder, veraltet, Widerspruchs-Abschnitte"`

### Task 2: Seite Pflege, Kacheln, Einstellungen (mit K6)
**Dateien:** `thebrain/api.py`, `thebrain/server.py`, `thebrain/web/overview.js`, neu `thebrain/web/care.js`, `app.js`, `app.css`, `index.html`; Tests `tests/test_api.py`, `tests/test_web_assets.py`
- `GET /api/v/<id>/care` (alle Listen), `GET /api/v/<id>/care/conflicts`. Neue Kacheln im Überblick (V3). Seite `#/pflege` mit aufklappbaren Listen und Sammelseite Widersprüche (V5). Einstellungen → Tresor → Pflege (V4). Hinweis „veraltet“ im Notizkopf (K6, „heute“ aus der Oberfläche).
- [ ] **Tests:** `test_care_view`, `test_care_settings_roundtrip`, `test_web_has_care_page`. Oberfläche per Playwright.
- [ ] Commit `"Seite Pflege mit Strukturprüfung und Sammelseite Widersprüche"`

### Task 3: Kommentare im Kern
**Dateien:** neu `thebrain/comments.py`, `thebrain/vaultwrite.py`, `thebrain/api.py`, `thebrain/server.py`; Tests `tests/test_comments.py`, `tests/test_vaultwrite.py`
- Dateiformat nach V7 lesen und schreiben (`parse_file`, `render_file`). Unbekannte Abschnitte und Text von Hand bleiben erhalten.
- `add(home, vault, rel, quote, before, after, line_from, line_to, text, clock)`, `update_text`, `set_status(…, status, clock)`, `list_for(rel)`, `list_all(status)`.
- `anchor(note_text, comment)` → Zeile von–bis oder `None` (losgelöst) nach V9.
- `vaultwrite.write_comment_file(root, comment_dir, rel, data, expected)`: nur im Kommentar-Ordner und nur mit `typ: kommentare` (V11).
- Schnittstellen: `GET /api/v/<id>/comments?note=`, `GET /api/v/<id>/comments/all?status=`, `POST …/comments` (neu), `PUT …/comments/<kid>` (Text/Status).
- [ ] **Tests:** `test_add_writes_only_comment_file`, `test_note_bytes_unchanged`, `test_file_format_roundtrip_keeps_manual_text`, `test_status_never_deletes`, `test_anchor_after_lines_inserted_above`, `test_anchor_nearest_of_multiple`, `test_anchor_detached`, `test_anchor_ignores_markdown_marks`, `test_write_comment_outside_dir_rejected`, `test_write_comment_conflict`, `test_comment_ids_unique_fixed_clock`.
- [ ] Commit `"Kommentare im Kern: Ablage im Tresor, Verankerung, Status"`

### Task 4: Kommentare im Leser (mit K2, K3)
**Dateien:** `thebrain/render.py`, neu `thebrain/web/comments.js`, `app.js`, `app.css`, `pages.js`, `index.html`; Tests `tests/test_render_inline.py`, `tests/test_web_assets.py`
- Renderer: `data-l` an Blöcken (V9). Markieren → „Kommentieren“, ⌥⌘M, Rechtsklick, Feld mit ⌘↩ (V8). Knopf „Kommentar“ im Notizkopf. Spalte bzw. Klappleiste mit den Kommentaren der Notiz und Knöpfen aus V10. Gelbe Markierung und Zahl im Notizkopf (K2). Seite `#/kommentare` und Zahl in der Seitenleiste (K3).
- [ ] **Tests:** `test_render_block_lines`, `test_render_lines_in_lists_and_tables`, `test_web_has_comment_ui`. Oberfläche per Playwright: markieren, kommentieren, Markierung erscheint, Status ändern.
- [ ] Commit `"Kommentieren im Leser, Seite Kommentare"`

### Task 5: Kommentare umsetzen im Kern
**Dateien:** neu `thebrain/revise.py`, `thebrain/entry.py` (gemeinsame Teile herausziehen: Regeln, Vorschlags-Speicher, Diff), `thebrain/claude_api.py`, `thebrain/api.py`, `thebrain/server.py`; Tests `tests/test_revise.py`, `tests/fake_claude.py`
- `build_request(note_text, comments, rules, link_titles)` (V13), `apply_changes(raw, changes)` (V14), `propose(…, comment_ids, ask, clock)`, `accept(…, proposal_id, expected, clock)`: Einzelsicherung, `replace_file`, danach Kommentare auf erledigt setzen (V16).
- `handoff_prompt(note, comments)` für V17. Lauf-Zusammenfassung merkt sich die Kommentar-Kennungen für „Kommentare als erledigt markieren“.
- Schnittstellen: `POST /api/v/<id>/revise/propose`, `…/accept`, `…/cancel`, `POST /api/runs/<id>/comments-done`.
- [ ] **Tests:** `test_apply_changes_replace_insert_delete`, `test_apply_changes_bottom_up_keeps_crlf_bom`, `test_apply_changes_rejects_overlap_range_count`, `test_apply_changes_keeps_header_fences`, `test_propose_with_fake_claude`, `test_propose_bad_json_no_change`, `test_accept_backs_up_then_marks_done`, `test_accept_conflict_nothing_written`, `test_accept_expired_fixed_clock`, `test_unknown_comment_ids_ignored`, `test_handoff_prompt_contains_comments`, `test_runs_comments_done_only_on_click`.
- [ ] Commit `"Kommentare umsetzen: Vorschlag mit Ersetzungen, Übernehmen, Hintergrund-Auftrag"`

### Task 6: Umsetzen in der Oberfläche (mit K4, K5)
**Dateien:** `thebrain/web/comments.js`, `entry.js`, `runs.js`, `app.js`, `app.css`, `thebrain/entry.py` / `thebrain/backup.py` (Wortdiff, Zurücknehmen), `thebrain/api.py`; Tests `tests/test_entry.py`, `tests/test_backup.py`, `tests/test_web_assets.py`
- „Umsetzen“ und „Kommentare umsetzen (N)“ (V12), Warteanzeige mit Abbrechen, Vorher/Nachher mit Übernehmen / Nochmal / Verwerfen (V16), „Als Auftrag im Hintergrund …“ (V17), Knopf auf der Lauf-Seite.
- K4: `diff_lines` liefert für geänderte Zeilenpaare zusätzlich Wortbereiche. Gilt auch für Eintrag und Sicherungen.
- K5: `POST /api/v/<id>/undo` mit Kennung der Einzelsicherung und dem Fingerabdruck nach dem Schreiben. Hinweis 5 Minuten (Uhr der Oberfläche).
- [ ] **Tests:** `test_word_diff_ranges`, `test_undo_restores_when_unchanged`, `test_undo_refuses_when_changed`, `test_undo_reopens_comments`, `test_web_has_revise_panel`. Oberfläche per Playwright mit Ersatz-Skript.
- [ ] Commit `"Kommentare umsetzen in der Oberfläche, wortgenaue Hervorhebung, Zurücknehmen"`

### Task 7: KI-Prüfung im Kern
**Dateien:** neu `thebrain/check.py`, `thebrain/store.py` (Suche nach seltenen Wörtern), `thebrain/claude_api.py`, `thebrain/api.py`, `thebrain/server.py`; Tests `tests/test_check.py`, `tests/fake_claude.py`
- `changed_notes(home, vault, db, limit)` (V18, Prüfstand in den App-Daten), `partners(db, graph, note, k=5)` (V19), `estimate(notes, engine, model)` (V18), `build_request` und `parse_answer` mit Beleg-Prüfung (V20, V21).
- `start(home, vault, notes, engine, clock)` im Faden, eine Prüfung zur Zeit, `status`, `cancel`, Bericht schreiben und die letzten 20 behalten (V22, V23). `ignore(home, vault, finding)`, `unignore`, Schlüssel nach V25.
- `to_comment(…)` → legt den Kommentar nach V24 über `comments.add` an.
- Schnittstellen: `POST /api/v/<id>/check/estimate`, `POST …/check/start`, `GET /api/checks/active`, `GET /api/checks/<id>`, `POST /api/checks/<id>/cancel`, `POST /api/checks/<id>/finding/<n>/comment`, `POST …/finding/<n>/ignore`, `GET/DELETE /api/v/<id>/check/ignored`.
- [ ] **Tests:** `test_changed_notes_by_hash`, `test_partners_links_first_then_cluster`, `test_partners_skip_comments_and_plans`, `test_request_size_limit`, `test_findings_without_quote_dropped`, `test_findings_foreign_partner_dropped`, `test_ignored_finding_skipped`, `test_one_check_at_a_time`, `test_cancel_stops_after_current`, `test_report_keep_20_private`, `test_to_comment_creates_anchored_comment`, `test_estimate_api_vs_claude_code`.
- [ ] Commit `"KI-Prüfung auf Widersprüche im Kern: Partner, Beleg-Prüfung, Bericht"`

### Task 8: KI-Prüfung in der Oberfläche (mit K8)
**Dateien:** `thebrain/web/care.js`, `app.js`, `app.css`, `pages.js`, `mac/Sources/main.swift` (Hinweis bei Ende); Tests `tests/test_web_assets.py`
- Knopf im Notizkopf und auf der Seite Pflege mit Schätzung vor dem Start (V18). Fortschritt und Abbrechen (V22). Berichtsseite `#/pruefung/<id>` mit „Als Kommentar übernehmen“ und „Kein Widerspruch“ (V23–V25), „Ausgeblendete Funde“. „Als Markdown kopieren“ (K8). Hinweis bei Ende über die vorhandene Hüllen-Nachricht `runDone` (verallgemeinert).
- [ ] **Tests:** `test_web_has_check_report`, `test_report_markdown_copy_format`. Oberfläche per Playwright mit Ersatz-Skript.
- [ ] Commit `"KI-Prüfung in der Oberfläche: Schätzung, Fortschritt, Bericht"`

### Task 9: Aufgaben wieder öffnen (K1) und Zielnotiz für den Posteingang (K7)
**Dateien:** `thebrain/vaultwrite.py`, `thebrain/api.py`, `thebrain/server.py`, `thebrain/store.py`, `app.js`, `pages.js`, `entry.js`; Tests `tests/test_vaultwrite.py`, `tests/test_api.py`
- `vaultwrite.set_task_open(root, rel, line, text, expected)`, `POST /api/v/<id>/task/open`, Schalter „Erledigte zeigen“.
- `GET /api/v/<id>/suggest-target?note=` (K7), Kopfzeile „Passt zu: …“, vorausgefülltes Eintragsfeld.
- [ ] **Tests:** `test_task_open_one_char`, `test_task_open_upper_x`, `test_task_open_conflict`, `test_task_open_backs_up_first`, `test_suggest_target_excludes_inbox`, `test_suggest_target_empty_note`.
- [ ] Commit `"Aufgaben wieder öffnen, passende Zielnotiz für den Posteingang"`

### Task 10: Kalender (K9)
**Dateien:** `mac/Sources/main.swift`, `mac/Info.plist`, neu `thebrain/calendar.py`, `thebrain/settings.py`, `thebrain/api.py`, `thebrain/server.py`, `app.js`, `pages.js`, `app.css`; Tests `tests/test_calendar.py`, `tests/test_mac_files.py`, `mac/smoke.sh`
- Hülle: `--calendar` (V26), Nachricht `calendarAccess` für die Erlaubnis (V27), Info.plist-Text.
- Kern: `calendar.py` mit austauschbarem Hilfsprogramm, Speicher mit Uhr (15 Minuten), `today(date)`, `search(q)`, Status. Einstellungen `calendar_on`, `calendar_ids`.
- Oberfläche: Einstellungen → Kalender, Terminkasten in der Tagesnotiz mit „Als Liste einfügen“ (V28), ⌘K-Gruppe „Termine“ (V29), Anbindungen-Übersicht (V30).
- Schnittstellen: `GET/PUT /api/calendar/settings`, `GET /api/calendar/day?date=`, `GET /api/calendar/search?q=`, `POST /api/v/<id>/calendar/append`.
- [ ] **Tests:** `test_calendar_off_by_default_no_helper_call`, `test_calendar_denied_status`, `test_calendar_day_sorted_allday_first`, `test_calendar_cache_with_fixed_clock`, `test_calendar_never_written_to_disk`, `test_calendar_append_uses_entry_append`, `test_info_plist_has_calendar_text`. Mac-Job: übersetzen; `smoke.sh` ruft `--calendar` auf und erwartet einen gültigen `status` (im CI ohne Erlaubnis: `notDetermined` oder `denied`).
- [ ] Commit `"Kalender lesen: Termine in der Tagesnotiz und in der Suche"`

### Task 11: Hülle, Version, Anleitung
- [ ] Menüs nach V32.
- [ ] `__version__ = "0.7.0"`. README: Abschnitt „ab 0.7“ mit Pflege, Kommentaren (Ordner, Format, Umsetzen), KI-Prüfung, Kalender (Erlaubnis), neuen Schreibregeln und Kürzeln.
- [ ] **Tests:** `test_version_is_0_7_0`. Übersetzen und Rauchtest im Mac-Job.
- [ ] Commit `"Hülle: neue Menüs; Version 0.7.0; Anleitung"`

---

## Nicht in Stufe 7
- Mail in jeder Form (Suche, Lesen, Verweise): von Sven am 30.11.2026 weggelassen.
- Lokale Kopie der Paperless-Texte für unterwegs.
- „KI sucht selbst die passende Notiz“ beim Eintrag mit KI. K7 schlägt Zielnotizen nur lokal ohne KI vor.
- Automatische oder zeitgesteuerte KI-Prüfung (entschieden: nur per Knopf).
- Schreiben in den Kalender oder in andere Dienste.
- Signieren und Beglaubigen der App bei Apple.
- Freier Texteditor (Konzept: Änderungen laufen über Kommentare und Claude).

## Risiken
- **Kalender-Erlaubnis bei unsignierter App:** Die App ist nur ad hoc signiert. macOS fragt deshalb vermutlich nach jedem Neubau bzw. Update erneut nach der Kalender-Erlaubnis. Dauerhaft löst das erst das Signieren. Im Bericht festhalten, wie es sich am Mac verhält.
- **Erlaubnis im Hilfsprogramm:** Das Lesen läuft im Hilfsprogramm, das der Kern startet (Kind der App). Wenn macOS die Erlaubnis dort nicht der App zuordnet, gibt es einen Ausweichweg: Die Hülle liest die Termine selbst und übergibt sie dem Kern über die lokale Schnittstelle mit Token (`POST /api/calendar/push`, nur im Speicher). Am Mac zuerst prüfen.
- **„Im Kalender öffnen“:** Für das gezielte Öffnen eines Termins gibt es keinen dokumentierten Weg. Ausweichweg: die Kalender-App am betreffenden Tag öffnen.
- **Verankerung im Leser:** Markierungen, die über mehrere Blöcke oder Tabellen gehen, sind schwierig. Ausweichweg: Dann gilt die Zeilenspanne der Blöcke, und das Zitat wird gekürzt.
- **Qualität der KI-Funde:** Es kann viele Fehlalarme geben. Dagegen helfen die Beleg-Prüfung (V21), „Kein Widerspruch“ (V25) und die Angabe der Sicherheit. Bei der Abnahme an echten Seiten prüfen.
- **Dauer der Prüfung über Claude Code:** etwa 20–60 Sekunden je Notiz. 20 Notizen können also bis zu 20 Minuten dauern. Deshalb läuft die Prüfung im Hintergrund und ist abbrechbar.

## Abnahme Stufe 7 (auf dem Mac)
1. `sh mac/build.sh install`, die App zeigt Version 0.7.0.
2. Überblick und Seite Pflege: Neue Kacheln und Listen erscheinen. Die Sammelseite „Widersprüche“ zeigt die bekannten Abschnitte aus den Wiki-Seiten, Abschnitte mit „_Keine._“ fehlen.
3. Einstellungen → Tresor → Pflege: Pflichtfeld eintragen, die Liste „Kopf-Felder fehlen“ füllt sich. Frist ändern, die Liste „veraltet“ ändert sich. Bei einer alten Seite steht „aktualisiert vor … Monaten“ im Notizkopf.
4. Im Leser Text markieren, „Kommentieren“ (auch ⌥⌘M), speichern: Die Stelle ist gelb, die Zahl im Notizkopf steigt, im Ordner `Kommentare/` liegt die Datei mit gleichem Pfad. Die Notiz selbst ist unverändert (Änderungszeit im Finder).
5. Oberhalb der kommentierten Stelle in einem anderen Programm Zeilen einfügen: Die Markierung sitzt weiter richtig. Das Zitat ganz löschen: Der Kommentar heißt „losgelöst“.
6. „Kommentare umsetzen“: Vorher/Nachher rot/grün mit hervorgehobenen Wörtern. Übernehmen: Die Datei ist geändert, unter Sicherungen liegt ein Einzelstand, der Kommentar ist erledigt. „Zurücknehmen“ holt den alten Stand zurück und öffnet den Kommentar wieder.
7. Notiz ändern, während der Vorschlag offen ist, dann Übernehmen: Meldung „inzwischen geändert“, nichts geschrieben.
8. „Als Auftrag im Hintergrund“: Der Lauf startet mit fertigem Auftrag. Danach „Kommentare als erledigt markieren“.
9. Seite Kommentare: alle offenen Kommentare, Zahl in der Seitenleiste, Filter funktioniert.
10. „Auf Widersprüche prüfen“ an einer Seite mit bekanntem Widerspruch: Die Schätzung erscheint, dann Fortschritt und Bericht mit beiden Zitaten. „Als Kommentar übernehmen“ legt den Kommentar an. „Kein Widerspruch“ blendet den Fund bei der nächsten Prüfung aus. „Als Markdown kopieren“ funktioniert.
11. „Geändertes prüfen“ auf der Seite Pflege: höchstens 20 Notizen, Abbrechen funktioniert, eine zweite Prüfung während einer laufenden wird abgelehnt.
12. Seite Aufgaben, „Erledigte zeigen“: Ein Klick auf ein abgehaktes Kästchen ergibt wieder `- [ ]` in der Datei.
13. Notiz im Posteingang öffnen: „Passt zu: …“ zeigt sinnvolle Notizen, ein Klick öffnet den Eintrag mit vorausgefülltem Text.
14. Einstellungen → Kalender: einschalten, „Zugriff erlauben“, macOS fragt einmal. Kalender abwählen funktioniert. Die Tagesnotiz zeigt die heutigen Termine. „Als Liste einfügen“ hängt sie an. ⌘K findet einen Termin der nächsten Wochen.
15. Nach einem Neubau (`sh mac/build.sh install`) beobachten: Fragt macOS erneut nach dem Kalender? (Ergebnis in den Bericht.) Kalender in den Systemeinstellungen verbieten: Die App zeigt „nicht erlaubt“, sonst keine Störung.
16. Menüs: *Bearbeiten → Kommentieren*, *Gehe zu → Pflege* und *Kommentare*.
