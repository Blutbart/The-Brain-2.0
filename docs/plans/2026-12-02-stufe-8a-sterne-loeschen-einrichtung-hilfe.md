# The Brain 2.0 – Stufe 8a: Sternenhimmel, Löschvormerkung, Einrichtungs-Prompt, Hilfe – Umsetzungsplan

> **Für ausführende Agenten:** Pflicht-Skill: superpowers:executing-plans. Schritte nutzen Checkboxen (`- [ ]`).

**Stand:** 02.12.2026, Thread „Kleines Update planen (Stufe 8a)“. Sven hat am 02.12.2026 um 21:50 Uhr mit „alles wie empfohlen“ geantwortet: Die Fragen F1–F7 gelten mit der Empfehlung (Tabelle „Entscheidungen“), die Vorschläge V1–V24 und K1–K7 sind bestätigt.

**Ziel:** Ein kleines Update auf 0.8.0. Der Sternenhimmel füllt jeden Bildschirm. Notizen lassen sich wie Favoriten „zum Löschen vormerken“ und in einer Liste nach Bestätigung entfernen. Die App erzeugt einen Einrichtungs-Prompt, mit dem Claude Code den Tresor ansieht und Anweisungen, Arbeitsordner und Vorlagen vorschlägt. Die Hilfe erklärt das Second Brain und den Prompt-Generator ausführlicher.

**Architektur:** Wie bisher: Python-Kern (nur Standardbibliothek), Web-Oberfläche ohne Build-Schritt, Swift-Hülle (eine Quelldatei, `swiftc`). Neu: `thebrain/trash.py` (Löschliste und Papierkorb), `thebrain/setup_prompt.py` (Einrichtungs-Prompt), Hüllen-Modus `--trash <Datei>`. Schreiben bzw. Entfernen im Tresor läuft weiter nur über `vaultwrite.py`.

**Grundlagen:**
- Stand `main` = 0.7.1 + PR #10/#11/#13 (c99b47e), 602 Tests grün (02.12.2026 in der Cloud geprüft).
- Vorhanden und wiederverwendbar: Favoriten in `ui-state.json` (`state._id_lists`, `app.js favorites()/toggleFavorite`), Seitenleisten-Abschnitt „Favoriten“, Einzelsicherung (`backup.create_single`), Zurücknehmen-Hinweis (K5 aus Stufe 7), Pflege-Listen „leer“ und „ohne Rückverweis“ (`care.py`), Übergabe an Claude Code im Terminal (`prompt.handoff`), Einrichtungs-Assistent (`setup.py`), Hilfsprogramm-Muster der Hülle (`--pdf-text`, `--calendar`).
- **Befund Sternenhimmel (Ursache gefunden):** In `web/overview.js` liegen die 1.400 Sterne in Wolken-Koordinaten (Breite `world·4`, Höhe `world·3`) und wandern mit dem Zoom (Faktor 0,6). Bei einem breiten Bildschirm richtet sich der Zoom nach der Höhe. Dann ist das Sternenfeld nur etwa 1,2-mal so breit wie das Fenster hoch ist. Bei 3440 × 1440 Pixeln sind das rund 1.700 Pixel, links und rechts bleibt es schwarz. Beim Herauszoomen wird es noch schmaler.
- **Konflikt mit einem Grundsatz:** Konzept und Hilfe sagen „Gelöscht wird nie etwas“ (`vaultwrite.py` Kopf, Hilfe Grundsatz 3 und Karte „Nichts löschen“). Punkt 2 ändert das. Deshalb F1.

## Entscheidungen für Stufe 8a (von Sven, 02.12.2026)

| Nr. | Thema | Entscheidung |
|---|---|---|
| E1 | Löschen (F1) | In den Papierkorb von macOS über die Hülle, vorher Einzelsicherung. Nie endgültig. |
| E2 | Grundsatz (F2) | „Die App löscht nur, was du in der Löschliste bestätigst, und nur in den Papierkorb. Vorher legt sie eine Sicherung an.“ |
| E3 | Vormerkung (F3) | In den App-Daten (`ui-state.json`) wie die Favoriten. Die Notiz bleibt unverändert. |
| E4 | Anhänge (F4) | Nur auf Wunsch im Bestätigungsfenster, nur ausschließlich dort eingebundene, Standard aus. |
| E5 | Einrichtungs-Prompt (F5) | Kopieren und „In Claude Code öffnen“. |
| E6 | Vorschläge von Claude (F6) | Anweisungen, Ordner, Vorlagen, Skills/Arbeitsordner, App-Einstellungen. Anlegen erst nach Svens Ja, App-Einstellungen trägt Sven selbst ein. |
| E7 | Version (F7) | 0.8.0. Den Tag pusht Sven selbst. |
| E8 | Kleine Funktionen | K1–K7 alle. |

## Fragen an Sven (beantwortet, Empfehlung jeweils fett)

| Nr. | Frage | Möglichkeiten | Empfehlung und Grund |
|---|---|---|---|
| F1 | Was heißt „löschen“? | (a) **In den Papierkorb von macOS**, vorher Einzelsicherung. (b) In einen Ordner „Gelöscht“ im Tresor verschieben. (c) Endgültig löschen. | **(a)**. Fühlt sich an wie Löschen im Finder, ist aber wiederherstellbar (Papierkorb und Sicherung). (b) läuft auch ohne Hülle, macht den Tresor aber nicht leerer. (c) widerspricht „Der Mensch entscheidet“ nicht, aber jedem Fehler fehlt der Rückweg. |
| F2 | Grundsatz neu fassen | „Gelöscht wird nie etwas“ wird zu: **„Die App löscht nur, was du in der Löschliste bestätigst, und nur in den Papierkorb. Vorher legt sie eine Sicherung an.“** | Ehrlich und weiter streng. Gilt in Hilfe, README, `vaultwrite.py`. |
| F3 | Wo wird die Vormerkung gespeichert? | (a) **In den App-Daten wie die Favoriten.** (b) Als Kopf-Feld `loeschen: ja` in der Notiz. | **(a)**. Vormerken ändert die Notiz nicht, ist sofort umkehrbar und braucht keine Sicherung. (b) sähe auch Claude, schreibt aber bei jedem Klick in die Datei. |
| F4 | Anhänge (Bilder, PDFs) mitlöschen? | (a) Nie. (b) **Auf Wunsch im Bestätigungsfenster, nur Anhänge, die ausschließlich in den gelöschten Notizen eingebunden sind, Standard aus.** | **(b)**. Ohne Haken bleibt alles wie bisher, verwaiste Anhänge zeigt die Pflege. |
| F5 | Einrichtungs-Prompt: Wie kommt er zu Claude? | (a) Nur kopieren. (b) **Kopieren und „In Claude Code öffnen“** (Terminal im Tresor-Ordner, wie die Übergabe aus der Vorplanung). | **(b)**. Im Terminal fragt Claude nach, und du entscheidest Punkt für Punkt im Gespräch. |
| F6 | Was darf Claude vorschlagen? | **Anweisungen für den Tresor (`CLAUDE.md` / `AGENTS.md`), Ordnerstruktur, Vorlagen, Skills und Arbeitsordner für Claude (`.claude/`), passende Einstellungen der App.** Anlegen erst nach deinem Ja, App-Einstellungen trägst du selbst ein. | Die App-Einstellungen bleiben in der App. Claude nennt nur die Werte. |
| F7 | Version | **0.8.0** oder 0.7.2 | **0.8.0**, weil neue Funktionen dazukommen. Den Tag pushst du selbst. |

## Vorschläge

### 1) Sternenhimmel füllt die ganze Fläche

| Nr. | Frage | Vorschlag | Begründung |
|---|---|---|---|
| V1 | Wie werden die Sterne verteilt? | Sterne liegen nicht mehr in Wolken-Koordinaten, sondern auf einer **Kachel** von 1.024 × 1.024 Bildpunkten, die nahtlos wiederholt wird. Die Kachel verschiebt sich beim Ziehen leicht mit (Tiefenwirkung, Faktor 0,15), der Zoom ändert die Sterngröße nicht. | Füllt jede Fenstergröße und jeden Zoom, auch 34 Zoll und mehrere Monitore. |
| V2 | Wie viele Sterne? | Feste Dichte (etwa 1 Stern je 2.500 Bildpunkte² im Fenster), höchstens 4.000 je Bild. Startwert wie bisher aus der Tresor-Kennung, also immer derselbe Himmel. | Gleiches Bild auf kleinem und großem Monitor, keine Leistungsspitzen. |
| V3 | Funkeln und „Bewegung aus“ | Unverändert: Funkeln nur bei eingeschalteter Bewegung. | wie bisher |
| V4 | Andere Stellen | Prüfen und gleich behandeln: Ansicht „Ebenen“ (schwarzer Grund), Hintergrund hinter der Figur in der Seitenleiste. Heller Modus bleibt beim Verlauf (füllt schon alles). | Ein Fehlerbild, eine Lösung. |

### 2) Zum Löschen vormerken

| Nr. | Frage | Vorschlag | Begründung |
|---|---|---|---|
| V5 | Vormerken | Knopf mit Papierkorb-Zeichen im Notizkopf neben dem Stern. Ein Klick merkt vor, ein zweiter hebt auf. Auch im Rechtsklick-Menü der Notizliste, in ⌘K („Zum Löschen vormerken“) und per ⌥⌘⌫. | wie Favoriten |
| V6 | Ablage | `ui-state.json`, neuer Schlüssel `trash_marks` je Tresor, höchstens 500, gleiche Bereinigung wie Favoriten (`_id_lists`). Vorgemerkte Notizen verschwinden aus den Favoriten nicht automatisch. | F3 |
| V7 | Sichtbarkeit | Seitenleiste: Abschnitt „Zum Löschen (3)“ unter den Favoriten, nur wenn etwas vorgemerkt ist. Im Leser ein dezentes Band „Zum Löschen vorgemerkt · Aufheben“. | Man vergisst nichts. |
| V8 | Seite Löschliste | `#/loeschen`: Tabelle mit Haken, Titel, Ordner, Größe, zuletzt geändert, **Zahl der Notizen, die hierher verweisen**. Unten: Gesamtgröße, „Vormerkung aufheben“, „Ausgewählte löschen (N) …“. | Alles, was man zum Entscheiden braucht, auf einen Blick. |
| V9 | Bestätigen | Eigenes Fenster in der App (kein Browser-Dialog): Liste der Namen, Hinweis „5 Verweise zeigen danach ins Leere“, Haken „Auch 2 Anhänge löschen, die nur hier eingebunden sind“ (F4, Standard aus), Knöpfe „Abbrechen“ und „In den Papierkorb“. Die Bestätigung zählt nur für genau diese Auswahl. | Kein versehentliches Löschen. |
| V10 | Ablauf im Kern | `trash.remove(…, rels, with_attachments, expected)` je Datei: Fingerabdruck prüfen (sonst überspringen und melden), Einzelsicherung (`backup.create_single`, Grund „Vor dem Löschen“), dann Hülle `--trash <Datei>`. Danach neu einlesen und Vormerkung entfernen. Ergebnis je Datei: gelöscht, übersprungen (geändert/fehlt), Fehler. | Nur Bestätigtes, nur Unverändertes, immer mit Rückweg. |
| V11 | Schreibschicht | `vaultwrite.move_to_trash(root, rel, expected, helper)`: nur Dateien im Tresor (`check_rel`, keine Symlinks), nur `.md` und Anhänge, nie Ordner, nie Kommentar-Ordner, nie App-Dateien. | Eine Stelle, strenge Regeln. |
| V12 | Ohne Hülle | Knopf „In den Papierkorb“ ausgegraut mit Hinweis „Nur in der Mac-App“. Vormerken und Liste gehen trotzdem. | Kein Ausweichen auf Löschen ohne Papierkorb. |
| V13 | Zurücknehmen | 5 Minuten lang „3 Notizen gelöscht · Zurücknehmen“ (Muster K5 aus Stufe 7). Die App legt die Dateien aus der Einzelsicherung wieder an, nur wenn der Pfad frei ist (exklusives Anlegen). Später geht es über Sicherungen oder den Papierkorb. | Fehler sind schnell behoben. |
| V14 | Was bleibt | Kommentare zur Notiz bleiben (erscheinen als „Kommentare zu fehlenden Notizen“), Läufe und Berichte bleiben. Verweise in anderen Notizen werden nicht verändert. | Löschen fasst nur die gewählten Dateien an. |

### 5) Einrichtungs-Prompt für Claude Code

| Nr. | Frage | Vorschlag | Begründung |
|---|---|---|---|
| V15 | Wo zu finden? | Einstellungen → Tresor → „Einrichtungs-Prompt …“, letzter Schritt des Einrichtungs-Assistenten und ⌘K („Einrichtungs-Prompt“). | Bei Neueinrichtung und später. |
| V16 | Zwei Arten | **Erst-Einrichtung** (Tresor neu oder unaufgeräumt) und **Nachjustieren** (bestehende Anweisungen prüfen und verbessern). Schalter oben im Fenster. | Ein Prompt für beide Fälle wäre unscharf. |
| V17 | Was die App einsammelt (lokal, ohne KI) | Ordnerbaum bis Tiefe 3 mit Zahl der Notizen je Ordner (höchstens 150 Ordner), vorhandene Anweisungsdateien (`CLAUDE.md`, `AGENTS.md`, `.claude/`-Inhalt nur als Namensliste), Vorlagen-Namen, die 20 häufigsten Tags, Bereiche aus der Wolke mit Namen und Größe, Pflege-Zahlen (leer, ins Leere, doppelte Titel), die Ordner-Einstellungen der App (Posteingang, Vorplanung, Projekte, Vorlagen, Kommentare, Tagesnotiz). **Keine Notiztexte.** Bei „Nachjustieren“ zusätzlich der Text der vorhandenen `CLAUDE.md`/`AGENTS.md` (höchstens 20.000 Zeichen). | Claude bekommt den Überblick, nicht den Inhalt. Claude kann im Terminal selbst nachlesen, wenn du es erlaubst. |
| V18 | Auftrag an Claude | Fester Text: (1) Struktur ansehen, nur lesen. (2) Vorschläge als nummerierte Liste in vier Gruppen: Anweisungen für den Tresor, Ordner und Vorlagen, eigene Arbeitsordner und Skills für Claude, Einstellungen für The Brain. (3) Je Vorschlag kurz begründen. (4) **Nichts anlegen oder ändern, bevor Sven den Punkt bestätigt.** (5) Nichts löschen, nichts verschieben. (6) Grundsätze der App einhalten (Markdown ist die Wahrheit, abgeleitete Dateien nie bearbeiten, keine Zugangsdaten in Dateien). | Der Mensch entscheidet, die KI liefert. |
| V19 | Fenster | Vorschau des fertigen Prompts (bearbeitbar), Zeichenzahl, Knöpfe „Kopieren“ und „In Claude Code öffnen“ (F5). Optional Feld „Was ich vorhabe“ (freier Text, wird in den Prompt eingefügt). | Du siehst genau, was rausgeht. |
| V20 | Neutral | Kein Bezug auf einen bestimmten Tresor. Ordnernamen kommen nur aus dem eingelesenen Tresor. | Nichts auf AI_OS zuschneiden. |

### 6) Hilfe erweitern

| Nr. | Frage | Vorschlag | Begründung |
|---|---|---|---|
| V21 | Second Brain ausführlich | Neuer Abschnitt nach „Worum es geht“: **„Was ist ein Second Brain?“** mit vier Teilen: *Was es ist* (ausgelagertes Gedächtnis, Ordner mit verknüpften Notizen), *Wozu* (Entlastung, Wiederfinden, Zusammenhänge sehen, Vorhaben vorbereiten), *Wie es funktioniert* (Erfassen → Einsortieren → Verdichten → Nutzen, als kleine Grafik im vorhandenen Stil), *Vorteile* (Karte je Vorteil: gehört dir, wächst mit, KI-tauglich, zukunftssicher als Text) und *Was es nicht ist* (kein Ablagestapel, kein Ersatz fürs Denken). | Svens Wunsch 6, einfache Sprache. |
| V22 | Prompt-Generator genauer | Neuer Abschnitt **„Vom Gedanken zum Prompt“**: Blöcke anlegen, Arten (Text, Tabelle, Bild, Code), Profile, Quellen aus dem Tresor, „Schärfen“ per KI (was gesendet wird, was es kostet), Kopieren oder an Claude Code übergeben, Projektordner erzeugen. Mit einem kurzen Beispiel von der Notiz bis zum fertigen Prompt. Dazu der Einrichtungs-Prompt (V15–V19). | Svens Wunsch 6. |
| V23 | Neue Funktionen nachtragen | Löschliste (V5–V14) im Abschnitt „Was die App kann“ und „Tastenkürzel“, Grundsatz 3 und Karte „Nichts löschen“ nach F2 anpassen. | Hilfe bleibt aktuell. |
| V24 | Rahmen | Weiter ohne externe Links (prüft `test_hilfe.py`), eine Quelle für App und eigene Seite, Inhaltsverzeichnis ergänzen. | wie bisher |

### Kleine Funktionen (Vorschläge)

| Nr. | Funktion | Vorschlag |
|---|---|---|
| K1 | Löschkandidaten aus der Pflege | In den Pflege-Listen „Leere Notizen“ und „Ohne Verweise“ je Zeile ein Knopf „Vormerken“ und oben „Alle vormerken“. Löschen bleibt in der Löschliste. |
| K2 | Vorgemerkte abgeblendet | In Suche, Notizliste und Wolke erscheinen vorgemerkte Notizen blasser und mit kleinem Zeichen. |
| K3 | Sternschnuppe | Ab und zu (etwa alle 40–90 Sekunden) zieht eine Sternschnuppe über den Himmel. Nur bei eingeschalteter Bewegung, abschaltbar unter Darstellung. Zufall mit festem Startwert, Tests unabhängig von der Uhr. |
| K4 | Sterndichte | Unter Darstellung: „Sterne: wenige / normal / viele“. |
| K5 | Glossar in der Hilfe | Kurze Erklärungen: Tresor, Wikilink, Rückverweis, Bereich (Cluster), Posteingang, Wiki-Seite, Quelle, Prompt, Claude Code, Lauf, Sicherung. Mit Sprungmarken. |
| K6 | Hilfe an Ort und Stelle | Kleines „?“ in Vorplanung, Löschliste und Einrichtungs-Prompt springt direkt zum passenden Abschnitt der Hilfe (`#/hilfe/<abschnitt>`). |
| K7 | Prompt für später merken | Der zuletzt erzeugte Einrichtungs-Prompt bleibt je Tresor in den App-Daten (nicht im Tresor) und lässt sich mit „Letzten Prompt zeigen“ wieder öffnen. |

## Globale Vorgaben

- Python nur Standardbibliothek. Oberfläche ohne Fremdbibliotheken, ohne Build-Schritt, ohne eigenen Netzzugriff.
- Swift: weiter eine Quelldatei, `swiftc`, kein Xcode. `FileManager.trashItem` ist Teil von macOS.
- Schreiben und Entfernen im Tresor nur über `vaultwrite.py`, nur nach Klick. Neu erlaubt: Datei in den Papierkorb (V11), nur nach Bestätigung in der Löschliste, mit Fingerabdruck und Einzelsicherung vorher. Endgültiges Löschen gibt es nicht.
- Der Einrichtungs-Prompt enthält keine Notiztexte (außer vorhandenen Anweisungsdateien bei „Nachjustieren“) und keine Zugangsdaten.
- Tests hängen nicht von Uhrzeit oder Datum ab, kein `sleep`, kein Netz. Papierkorb über ein Ersatz-Hilfsprogramm, Claude Code über `tests/fake_claude.py`.
- Keine persönlichen Pfade, Namen oder Regeln im Code, in Tests oder im Paket. Testdaten erfunden.
- Texte in Oberfläche, Meldungen und Commits auf Deutsch.
- Testbefehl: `python3 -m unittest discover -s tests -v`

## Prüfschwerpunkte

1. **Nur Bestätigtes wird gelöscht:** Ohne Bestätigung, bei geändertem Fingerabdruck oder außerhalb des Tresors wird nichts entfernt. Vor jedem Entfernen liegt eine Einzelsicherung vor. → Task 3.
2. **Nie endgültig:** Es gibt keinen Weg, der `unlink` auf eine Tresor-Datei ausführt. → Task 3 (Test durchsucht den Kern).
3. **Vormerken ändert keine Datei:** Die Notiz bleibt Byte für Byte gleich. → Task 2.
4. **Sternenhimmel deckt alles ab:** bei 1280 × 800, 3440 × 1440 und 5120 × 1440, eingezoomt und herausgezoomt. → Task 1.
5. **Einrichtungs-Prompt ist neutral und datensparsam:** keine Notiztexte, keine festen Ordnernamen, Größe begrenzt. → Task 5.

---

### Task 0: Plan ins Repo
- [ ] Plan nach `docs/plans/2026-12-02-stufe-8a-sterne-loeschen-einrichtung-hilfe.md`. Commit `"Plan für Stufe 8a"`.

### Task 1: Sternenhimmel als Kachel (mit K3, K4)
**Dateien:** `thebrain/web/overview.js`, `thebrain/web/app.js` (Darstellung), `thebrain/state.py`; Tests `tests/test_state.py`, `tests/test_web_assets.py`
- Sterne einer Kachel aus dem Startwert der Tresor-Kennung, Zeichnen mit Versatz modulo Kachelgröße, Dichte nach V2 und K4. Sternschnuppe (K3) mit eigenem Zufall, nur bei `motion`.
- `APPEARANCE`: `stars` („normal“, „few“, „many“), `shooting` (Ja/Nein, Standard Ja).
- [ ] **Tests:** `test_appearance_stars_default`, `test_appearance_shooting_bool`. Per Playwright: Fenster 3440 × 1440 und 5120 × 1440, dunkel, Bild in 8 senkrechte Streifen teilen, in jedem Streifen helle Punkte; dasselbe nach dreimal Herauszoomen.
- [ ] Commit `"Sternenhimmel füllt jede Fenstergröße, Sternschnuppe, Sterndichte"`

### Task 2: Vormerken (mit K2)
**Dateien:** `thebrain/state.py`, `thebrain/web/app.js`, `pages.js`, `app.css`, `overview.js`; Tests `tests/test_state.py`, `tests/test_web_assets.py`
- `trash_marks` wie `favorites` (V6). Knopf im Notizkopf, Band im Leser, Seitenleisten-Abschnitt, ⌘K, Rechtsklick (V5, V7). Abblenden (K2).
- [ ] **Tests:** `test_trash_marks_clean_like_favorites`, `test_trash_marks_unknown_vault_dropped`, `test_trash_marks_limit`, `test_web_has_trash_mark`. Playwright: vormerken, Seitenleiste zeigt Zahl, Datei unverändert.
- [ ] Commit `"Notizen zum Löschen vormerken"`

### Task 3: Löschen in den Papierkorb im Kern
**Dateien:** neu `thebrain/trash.py`, `thebrain/vaultwrite.py`, `thebrain/api.py`, `thebrain/server.py`, `thebrain/backup.py`; Tests neu `tests/test_trash.py`, `tests/test_vaultwrite.py`, `tests/fake_trash.py`
- `trash.candidates(db, rels)`: Größe, Änderungszeit, eingehende Verweise, Anhänge nur hier (V8, F4).
- `vaultwrite.move_to_trash` (V11), Hilfsprogramm über Umgebungsvariable wie beim PDF-Helfer (`THEBRAIN_TRASH_HELPER`).
- `trash.remove` (V10), `trash.undo(token)` (V13, exklusives Anlegen aus der Sicherung, nur 5 Minuten, Uhr als Parameter).
- Schnittstellen: `POST /api/v/<id>/trash/preview`, `POST …/trash/remove`, `POST …/trash/undo`.
- [ ] **Tests:** `test_remove_backs_up_first`, `test_remove_skips_changed_fingerprint`, `test_remove_rejects_outside_vault_symlink_folder`, `test_remove_rejects_comment_dir`, `test_remove_without_helper_refused`, `test_attachments_only_when_exclusive`, `test_undo_restores_when_free`, `test_undo_refuses_when_path_taken`, `test_undo_expired_fixed_clock`, `test_no_unlink_on_vault_files` (Quelltext-Prüfung), `test_marks_cleared_after_remove`.
- [ ] Commit `"Vorgemerkte Notizen nach Bestätigung in den Papierkorb, mit Sicherung und Zurücknehmen"`

### Task 4: Löschliste in der Oberfläche und Hülle (mit K1)
**Dateien:** `thebrain/web/pages.js`, `app.js`, `app.css`, `care.js`, `mac/Sources/main.swift`, `mac/smoke.sh`; Tests `tests/test_web_assets.py`, `tests/test_mac_files.py`
- Seite `#/loeschen` (V8), Bestätigungsfenster (V9), Hinweis mit Zurücknehmen (V13), ausgegraut ohne Hülle (V12). Knöpfe in den Pflege-Listen (K1).
- Hülle: `--trash <Datei>` mit `FileManager.default.trashItem`, Antwort als JSON (`ok`, Fehlertext). Menü *Bearbeiten → Zum Löschen vormerken* (⌥⌘⌫), *Gehe zu → Löschliste*.
- [ ] **Tests:** `test_web_has_trash_page`, `test_swift_has_trash_mode`. Mac-Job: übersetzen, `smoke.sh` legt eine Wegwerf-Datei an und ruft `--trash` auf. Playwright mit Ersatz-Hilfsprogramm: vormerken, Liste, bestätigen, Datei weg, Zurücknehmen.
- [ ] Commit `"Löschliste mit Bestätigung, Papierkorb über die Hülle"`

### Task 5: Einrichtungs-Prompt (mit K7)
**Dateien:** neu `thebrain/setup_prompt.py`, `thebrain/api.py`, `thebrain/server.py`, `thebrain/web/setup.js`, `app.js`; Tests neu `tests/test_setup_prompt.py`
- `collect(root, vault, db, mode)` (V17), `build(collected, mode, intent)` (V18), Größe höchstens 40.000 Zeichen, Kürzen mit Hinweis. Übergabe über `prompt.handoff` (F5). Letzten Prompt merken (K7).
- Schnittstellen: `POST /api/v/<id>/setup-prompt` (Vorschau), `POST …/setup-prompt/handoff`.
- [ ] **Tests:** `test_collect_no_note_text`, `test_collect_tree_depth_and_limit`, `test_collect_finds_claude_md_agents_md`, `test_followup_includes_rules_text_limited`, `test_build_has_confirm_rule`, `test_build_uses_vault_folder_settings`, `test_no_fixed_folder_names`, `test_handoff_with_fake_runner`, `test_last_prompt_in_app_data_only`.
- [ ] Commit `"Einrichtungs-Prompt für Claude Code"`

### Task 6: Hilfe erweitern (mit K5, K6)
**Dateien:** `thebrain/web/hilfe.html`, `hilfe.css`, `help.js`, `app.js`, `planner.js`; Tests `tests/test_hilfe.py`
- Abschnitte nach V21–V24, Glossar (K5), Sprungziele `#/hilfe/<abschnitt>` und „?“-Knöpfe (K6). Grundsatz 3 und „Nichts löschen“ nach F2.
- [ ] **Tests:** bestehende Prüfung „keine externen Links“ bleibt grün; neu `test_hilfe_has_second_brain_section`, `test_hilfe_has_prompt_section`, `test_hilfe_glossary_anchors`, `test_hilfe_mentions_trash_rule`.
- [ ] Commit `"Hilfe: Second Brain und Prompt-Generator ausführlich, Glossar"`

### Task 7: Version und Anleitung
- [ ] `__version__ = "0.8.0"`. README (DE/EN): Abschnitt „ab 0.8“ mit Löschliste und neuer Löschregel, Einrichtungs-Prompt. `release-text.md` aktualisieren.
- [ ] **Tests:** `test_version_is_0_8_0`. Ganze Testreihe, Mac-Job.
- [ ] Commit `"Version 0.8.0, Anleitung"`

---

## Nicht in Stufe 8a
- Wissenszuwachs über den Tag (kommt als eigene Stufe).
- Skills und MCP-Clients als Satelliten in der Karte (eigene Stufe).
- Endgültiges Löschen, Papierkorb leeren, Ordner löschen.
- Anpassen von Verweisen in anderen Notizen nach dem Löschen.
- Claude legt beim Einrichtungs-Prompt selbst etwas an, ohne dass du zustimmst.

## Risiken
- **Papierkorb bei iCloud Drive:** Dateien aus iCloud Drive landen im Papierkorb bzw. unter „Zuletzt gelöscht“ von iCloud. Auf dem Mac prüfen, ob `trashItem` dort zuverlässig arbeitet und was andere Geräte sehen. Ausweichweg: Wahl (b) aus F1 als Einstellung.
- **Rechte der Hülle:** Die App ist nur ad hoc signiert. Bei Ordnern unter „Dokumente“ oder „Schreibtisch“ kann macOS einmal nach Zugriff fragen. In der Abnahme beobachten.
- **Leistung der Sterne auf 5K:** Bis 4.000 Sterne je Bild sind unkritisch, sonst die Kachel einmal vorzeichnen und nur das Funkeln einzeln.
- **Einrichtungs-Prompt zu groß:** Sehr große Tresore haben viele Ordner. Begrenzung (V17) und Kürzen mit Hinweis.

## Abnahme Stufe 8a (auf dem Mac)
1. `sh mac/build.sh install`, die App zeigt Version 0.8.0.
2. Wolke im dunklen Modus auf dem 34-Zoll-Monitor im Vollbild: Sterne bis in alle Ecken, auch nach Herauszoomen und Verschieben. Eine Sternschnuppe erscheint, „Bewegung aus“ stoppt sie.
3. Notiz vormerken (Knopf, ⌥⌘⌫, ⌘K): Seitenleiste zeigt „Zum Löschen (1)“, Band im Leser, Änderungszeit der Datei im Finder unverändert. Aufheben geht.
4. Löschliste: Spalten stimmen, Verweis-Zahl passt. „Ausgewählte löschen“ zeigt das Bestätigungsfenster. Bestätigen: Dateien liegen im Papierkorb von macOS, unter Sicherungen liegt ein Stand „Vor dem Löschen“.
5. „Zurücknehmen“ innerhalb von 5 Minuten: Dateien sind wieder da.
6. Datei in einem anderen Programm ändern, dann löschen: Meldung „inzwischen geändert, übersprungen“.
7. Haken „Anhänge mitlöschen“: nur Anhänge, die sonst nirgends eingebunden sind, landen im Papierkorb.
8. Pflege → Leere Notizen → „Vormerken“ füllt die Löschliste.
9. Einrichtungs-Prompt (Einstellungen → Tresor): Vorschau ohne Notiztexte, „Kopieren“ geht, „In Claude Code öffnen“ startet das Terminal im Tresor. Claude listet Vorschläge und legt nichts an, bevor du zustimmst.
10. Hilfe (⌘?): neue Abschnitte „Was ist ein Second Brain?“ und „Vom Gedanken zum Prompt“, Glossar, „?“ in der Vorplanung springt an die richtige Stelle. Die neue Löschregel steht bei den Grundsätzen.
