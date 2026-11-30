# The Brain 2.0 – Stufe 5: Sicherung, Wiedervorlage, PDF-Suche, Update-Hinweis – Umsetzungsplan

> **Für ausführende Agenten:** Pflicht-Skill: superpowers:executing-plans. Schritte nutzen Checkboxen (`- [ ]`).

**Stand:** 30.11.2026, mit Sven abgestimmt (Thread „Stufe 5 planen“). Die Punkte unter „Entscheidungen“ hat Sven getroffen. Die Vorschläge V1–V23 hat Sven am 30.11.2026 bestätigt.

**Ziel:** Nach Version 1 wird The Brain sicherer und alltagstauglicher. Bevor Claude Code im Tresor arbeitet, legt die App eine Sicherung an; man sieht Vorher/Nachher und holt Dateien zurück. Notizen bekommen eine Wiedervorlage per Knopf. PDFs mit Textebene sind durchsuchbar. Die App meldet neue Versionen auf GitHub. Dazu acht kleine Funktionen (K1–K8).

**Architektur:** Wie bisher: Python-Kern (nur Standardbibliothek) liest, sucht und schreibt; die Web-Oberfläche zeigt nur an; die Swift-Hülle liefert Fenster, Menüs und jetzt auch das Auslesen von PDF-Text (PDFKit). Neu im Kern: `backup.py` (Sicherungen), `review.py` (Wiedervorlage), `pdftext.py` (Zwischenspeicher für PDF-Text), `update.py` (Versionsprüfung). Schreiben in den Tresor weiter nur über `vaultwrite.py`.

**Grundlagen:**
- [Konzept](https://claude.ai/artifact/QtQXs5Nm6J9newZp6WyHnZ) (freigegeben 29.11.2026); Liste „Nach Version 1“
- Stand `main` = v0.4.0 (451f8b4), 327 Tests
- Bericht und Abnahme Stufe 4: `stufe-4-bericht.md`, `stufe-4-abnahme.md`

## Entscheidungen für Stufe 5 (von Sven, 30.11.2026)

| Nr. | Thema | Entscheidung |
|---|---|---|
| E1 | Umfang | Stufe 5 = Update-Hinweis, Sicherung vor Claude-Änderung, Wiedervorlage, PDF-Suche. **Paperless wird eigene Stufe 6.** |
| E2 | Sicherung | Einfache Dateikopie, kein Git im Tresor. |
| E3 | Zurückholen | Die App darf beim Zurückholen eine Datei überschreiben: nur nach Bestätigung, vorher sichert sie den aktuellen Stand. |
| E4 | Wiedervorlage | Wird per Knopf gesetzt. Die App darf dafür gezielt den Kopf einer Notiz ändern (vorher Sicherung). |
| E5 | Kleine Funktionen | K1–K8 alle umsetzen. |
| E6 | Mac-Punkte Stufe 4 | ⌥⌘J, Übergabe ans Terminal, Bild in Vorplanung, ⌘Q mit Anmeldestart: von Sven geprüft, alle in Ordnung. |
| E7 | Rahmen (weiter gültig) | Nichts auf AI_OS zuschneiden. Nur Standardbibliothek, keine Fremdbibliotheken, kein Xcode. Tests unabhängig von Datum und Uhrzeit. |

## Vorschläge (von Sven bestätigt am 30.11.2026)

| Nr. | Frage | Vorschlag | Begründung |
|---|---|---|---|
| V1 | Was wird gesichert? | Alle Markdown-Dateien (`.md`) des Ordners, in dem Claude Code startet (Projektordner oder ganzer Tresor), mit denselben Ausschlussregeln wie beim Einlesen. Keine Bilder, keine PDFs. | Claude ändert fast nur Markdown. Bilder und PDFs machen die Sicherung groß und langsam. |
| V2 | Wohin? | In die App-Daten: `~/Library/Application Support/The Brain 2.0/sicherungen/<Tresor-ID>/<JJJJ-MM-TT HHMMSS>/`, dazu `inhalt.json` mit Pfad, Größe, Änderungszeit und SHA-256 je Datei. Nie in den Tresor (kein iCloud-Verkehr). | Liegt neben den übrigen App-Daten, wird nie synchronisiert. |
| V3 | Wie viele Stände? | **10 je Tresor**, der älteste fällt weg. Schalter in den Einstellungen, Zahl änderbar (3–50). | Wie besprochen. |
| V4 | Wann wird gesichert? | Automatisch vor jeder „An Claude Code übergeben“, vor jedem Zurückholen und vor dem Setzen einer Wiedervorlage (dann nur die eine Datei). Dazu Knopf „Jetzt sichern“ unter Einstellungen → Sicherung. Grund steht in der Liste („vor Übergabe: Projekt X“). | Genau die Momente, in denen sich etwas ändern kann. |
| V5 | Obergrenze | Über 300 MB oder 20.000 Dateien fragt die App nach: „Ohne Sicherung übergeben?“ oder „Abbrechen“. | Schützt vor sehr langen Kopien. |
| V6 | Vorher/Nachher | Seite „Sicherungen“: Liste der Stände; Klick zeigt geänderte, neue und fehlende Dateien. Je Datei eine Gegenüberstellung der Zeilen (Python `difflib`, rot entfernt, grün neu). | Erfüllt „Kommentieren statt Bearbeiten mit Vorher/Nachher“ für Änderungen durch Claude. |
| V7 | Zurückholen | Je Datei oder „Alle geänderten zurückholen“. Bestätigungsfenster mit Liste. Erst Sicherung des aktuellen Stands, dann Überschreiben über `vaultwrite.replace_file` mit Fingerabdruck (Datei darf sich seit dem Anzeigen nicht geändert haben). Fehlende Dateien werden neu angelegt. Neue Dateien (von Claude angelegt) werden **nicht** gelöscht, nur angezeigt. | Die App löscht weiterhin nie. |
| V8 | Feld der Wiedervorlage | `wiedervorlage: JJJJ-MM-TT` im Kopf der Notiz. Feldname in den Einstellungen änderbar. Die App liest es auch, wenn du es von Hand oder Claude es einträgt. | Lesbar in jedem Programm, kein verstecktes Format. |
| V9 | Knopf im Notizkopf | „Wiedervorlage“ mit Auswahl: morgen, in 1 Woche, in 1 Monat, Datum wählen, entfernen. Die App ändert nur diese eine Zeile im Kopf; der Rest der Datei bleibt Byte für Byte gleich. Hat die Notiz keinen Kopf, legt sie einen an. | Kleinstmögliche Änderung an einer fremden Datei. |
| V10 | Anzeige | Eintrag „Wiedervorlage“ im Menü der Seitenleiste mit Zahl der fälligen Notizen (heute und überfällig). Seite mit drei Gruppen: überfällig, heute, demnächst (14 Tage). Knopf „Erledigt“ entfernt das Feld, „+1 Woche“ verschiebt. Keine Mitteilung vom System. | Ruhig, ohne Störungen. |
| V11 | PDF-Text auslesen | Die Hülle bekommt einen Modus `--pdf-text <Datei>`: sie liest den Text je Seite mit PDFKit und gibt ihn als JSON aus. Der Kern ruft das auf (Pfad der Hülle kommt über eine Umgebungsvariable). Nur PDFs mit Textebene, keine Texterkennung für Scans (kommt mit Paperless). Nicht geladene iCloud-Dateien werden übersprungen. | Kein Fremdwerkzeug, eine Quelldatei bleibt. |
| V12 | Zwischenspeicher | Ausgelesener Text liegt in den App-Daten (`pdftext/<Tresor-ID>.sqlite`), Schlüssel: Pfad, Größe, Änderungszeit. Nur neue oder geänderte PDFs werden ausgelesen. Obergrenze je PDF 50 MB bzw. 500 Seiten. | Neu-Einlesen bleibt schnell. |
| V13 | PDF in der Suche | PDFs erscheinen in der ⌘K-Suche mit eigenem Zeichen und „Seite N“. Klick öffnet das PDF im Standardprogramm (Vorschau). Schalter „PDFs durchsuchen“ je Tresor, Standard an. Läuft ohne Hülle (Tests, Linux), fehlen PDF-Treffer einfach. | Wie bei den Anhängen bisher. |
| V14 | Update-Hinweis | Höchstens einmal am Tag fragt der Kern `api.github.com/repos/Blutbart/The-Brain-2.0/releases/latest` ab (ohne Anmeldung, das Repo ist öffentlich). Ist die Version neuer, erscheint unten links beim Profil ein Punkt und in „Profil & Darstellung“ der Hinweis mit Link zur Release-Seite und „Diese Version überspringen“. Die App lädt und installiert nichts selbst. Schalter „Nach Updates suchen“, **Standard an**. | Erste Netzverbindung außer der API: darum abschaltbar. |
| V15 | K1 Tagesnotiz | ⌘D und Menüpunkt „Tagesnotiz“. Datei `<Ordner>/JJJJ-MM-TT.md`, Ordner je Tresor einstellbar, Standard = Posteingang. Gibt es `<Vorlagen>/Tagesnotiz.md`, wird sie mit `{{datum}}` verwendet. Gibt es die Datei schon, wird sie nur geöffnet. | ⌘D ist im Menü noch frei. |
| V16 | K2 Aufgaben | Seite „Aufgaben“: alle offenen `- [ ]` aus allen Notizen, gruppiert nach Notiz. Klick öffnet die Notiz an der Stelle. Nur lesen, Abhaken erst später. | Kein Schreiben in fremde Dateien nötig. |
| V17 | K3 Posteingang-Zähler | Zahl der Notizen im Posteingang neben „Erfassen“ in der Seitenleiste. | |
| V18 | K4 Suchen in der Notiz | ⌘F öffnet ein kleines Suchfeld über der Leseansicht, Treffer gelb, ↩ / ⇧↩ springen weiter. | Ohne Hülle machbar. |
| V19 | K5 Schriftgröße | ⌘+ / ⌘− / ⌘0 (ganze Ansicht) gibt es schon; neu wird der Wert gemerkt. Dazu „Schriftgröße Lesetext“ (Klein, Mittel, Groß) unter Profil & Darstellung. | Die Kürzel sind schon belegt; doppelt nicht nötig. |
| V20 | K6 Verweis-Vorschau | Beim Darüberfahren über einen Verweis (nach 0,4 s) kleines Fenster mit Titel und den ersten 300 Zeichen. | |
| V21 | K7 Zuletzt geändert | Seite „Zuletzt geändert“: Notizen der letzten 7 Tage nach Änderungszeit, neueste oben, Schalter 1 / 7 / 30 Tage. | Zeigt, was Claude angefasst hat. |
| V22 | K8 Im Editor öffnen | Knopf im Notizkopf und ⌥⌘E: öffnet die Datei im Standardprogramm für Markdown (`open <Pfad>`). | |
| V23 | Version | 0.5.0. Den Tag pushst du selbst. | wie bisher |

**Von Sven bestätigt (30.11.2026):** alle Vorschläge V1–V23 unverändert.

## Globale Vorgaben

- Python nur Standardbibliothek. Oberfläche ohne Fremdbibliotheken, ohne Build-Schritt, ohne Netzzugriff (Ausnahmen: API-Aufruf und Versionsprüfung laufen im Kern).
- Swift: weiter eine Quelldatei, gebaut mit `swiftc`, kein Xcode.
- Schreiben in den Tresor nur über `vaultwrite.py`, nur nach Klick, nie löschen. Neu erlaubt: Überschreiben beim Zurückholen (E3) und die eine Kopfzeile der Wiedervorlage (E4), beide nur mit Fingerabdruck und vorheriger Sicherung.
- Zugangsdaten nie in Dateien, nie im Protokoll, nie in Fehlermeldungen.
- Tests hängen nicht von Uhrzeit oder Datum ab: „heute“ und „jetzt“ kommen als Parameter (Uhr-Objekt), keine Zeitmessung als Testbedingung, kein `sleep` zur Synchronisation, kein Netz in Tests (Abruf als austauschbare Funktion).
- Keine persönlichen Pfade, Namen oder Regeln im Code, in Tests oder im Paket.
- Texte in Oberfläche, Meldungen und Commits auf Deutsch.
- Testbefehl: `python3 -m unittest discover -s tests -v`

## Prüfschwerpunkte

1. **Zurückholen ohne Verlust:** Vor jedem Überschreiben liegt eine Sicherung; geänderte Datei seit Anzeige → Konflikt statt Überschreiben; nie löschen. → Task 2, 3.
2. **Kopfänderung minimal:** Wiedervorlage ändert genau eine Zeile; Rest byteweise gleich (auch CRLF, BOM, Kopf mit Kommentaren). → Task 4.
3. **Sicherung bleibt außerhalb des Tresors** und folgt keinen Verknüpfungen (Symlinks). → Task 2.
4. **PDF-Auslesen stört nicht:** Fehlende Hülle, kaputte oder verschlüsselte PDFs führen nicht zum Abbruch des Einlesens. → Task 6.
5. **Versionsprüfung:** höchstens einmal am Tag, abschaltbar, Fehler (kein Netz) still. → Task 8.

---

### Task 0: Plan ins Repo
- [ ] Plan nach `docs/plans/2026-11-30-stufe-5-sicherung-wiedervorlage-pdf.md`. Commit `"Plan für Stufe 5"`.

### Task 1: Einlesen erweitern (Grundlage für Wiedervorlage, K2, K3, K7)
**Dateien:** `thebrain/note.py`, `thebrain/store.py`, `thebrain/indexer.py`, `thebrain/config.py`; Tests `tests/test_note.py`, `tests/test_store.py`, `tests/test_config.py`
- `Note` bekommt `mtime` (aus `stat`), `review` (Datum aus dem Wiedervorlage-Feld, sonst leer; ungültige Werte → Warnung, kein Abbruch) und `tasks` (Liste aus Zeilennummer und Text offener `- [ ]`, nicht in Code-Blöcken).
- Datenbank Schema 3: Spalten `mtime`, `review` in `notes`; neue Tabelle `tasks(note_id, line, text)`.
- `VaultConfig`: `review_field = "wiedervorlage"`, `daily_dir = ""` (leer = Posteingang), `pdf_search = True`, `backup_keep = 10`.
- [ ] **Tests:** `test_note_review_date_parsed`, `test_note_review_invalid_warns`, `test_tasks_open_only_outside_code`, `test_store_schema_3_columns`, `test_old_schema_triggers_rebuild`, `test_vault_config_new_defaults`.
- [ ] Commit `"Einlesen: Änderungszeit, Wiedervorlage und offene Aufgaben je Notiz"`

### Task 2: Sicherung im Kern
**Dateien:** Neu `thebrain/backup.py`; `thebrain/vaultwrite.py`; Tests `tests/test_backup.py`
- `create(home, vault_id, root, folder_rel, reason, clock, limits)` → kopiert alle `.md` unter `folder_rel` (Ausschlussregeln, keine Symlinks) in einen neuen Stand, schreibt `inhalt.json`, löscht danach die ältesten über `backup_keep`. Über der Obergrenze `BackupTooLarge` mit Größe und Anzahl.
- `create_single(home, vault_id, root, rel, reason, clock)` für eine Datei (Wiedervorlage).
- `list_backups(home, vault_id)`, `compare(home, vault_id, backup_id, root)` → geändert / neu / fehlend mit Fingerabdruck des aktuellen Stands, `diff(…, rel)` → Zeilen mit `+`/`-`/` ` (difflib).
- `restore(home, vault_id, backup_id, root, rels, expected, clock)`: erst `create` des aktuellen Stands (Grund „vor Zurückholen“), dann je Datei `replace_file` mit Fingerabdruck bzw. `create_file` bei fehlender Datei. Ergebnis je Datei: ok / Konflikt.
- Ordner der Sicherungen `0700`, Dateien `0600`.
- [ ] **Tests:** `test_backup_copies_md_only`, `test_backup_respects_exclude_and_symlinks`, `test_backup_keeps_n`, `test_backup_too_large`, `test_compare_changed_new_missing`, `test_diff_lines`, `test_restore_backs_up_first`, `test_restore_conflict_when_changed`, `test_restore_recreates_missing`, `test_restore_never_deletes_new`, `test_backup_outside_vault`.
- [ ] Commit `"Sicherung im Kern: Stände anlegen, vergleichen, zurückholen"`

### Task 3: Sicherung in Übergabe und Oberfläche
**Dateien:** `thebrain/prompt.py`, `thebrain/api.py`, `thebrain/server.py`, Oberfläche (`app.js`, neu Seite `#/sicherungen`); Tests `tests/test_prompt.py`, `tests/test_api.py`, `tests/test_server.py`
- `handoff` bekommt `before=`-Rückruf: Sicherung vor dem Öffnen des Terminals. Bei `BackupTooLarge` Antwort `{"ask": "too_large", …}`; die Oberfläche fragt „Ohne Sicherung übergeben?“ und schickt dann `skip_backup: true`.
- Schnittstellen: `GET /api/v/<id>/backups`, `GET …/backups/<b>`, `GET …/backups/<b>/diff?path=`, `POST …/backups` (Jetzt sichern), `POST …/backups/<b>/restore`.
- Oberfläche: Seite „Sicherungen“ (Liste, Vergleich, Gegenüberstellung, Zurückholen mit Bestätigung), Einstellungen → Sicherung (an/aus, Anzahl, Jetzt sichern, Ordner im Finder zeigen).
- [ ] **Tests:** `test_handoff_backs_up_before_terminal`, `test_handoff_too_large_asks`, `test_handoff_skip_backup`, `test_backups_api_list_compare_diff`, `test_restore_api_requires_expected`, `test_diff_path_checked`.
- [ ] Commit `"Sicherung vor Übergabe an Claude Code, Seite Sicherungen mit Vorher/Nachher"`

### Task 4: Wiedervorlage im Kern
**Dateien:** Neu `thebrain/review.py`; `thebrain/vaultwrite.py`, `thebrain/api.py`, `thebrain/server.py`; Tests `tests/test_review.py`, `tests/test_vaultwrite.py`
- `vaultwrite.set_header_field(root, rel, key, value_or_None, expected)`: ändert oder ergänzt genau eine Zeile `key: value` im Kopf, entfernt sie bei `None`, legt bei fehlendem Kopf einen an. Zeilenenden und BOM bleiben. Nur mit Fingerabdruck.
- `review.due(db, today)` → überfällig / heute / demnächst (14 Tage). `review.set(…, when, clock)`: `when` = `morgen`, `woche`, `monat`, Datum oder `entfernen`; vorher `backup.create_single`.
- Schnittstellen: `GET /api/v/<id>/review`, `POST /api/v/<id>/review?id=<Notiz>`.
- [ ] **Tests:** `test_set_field_changes_one_line`, `test_set_field_adds_header`, `test_set_field_removes`, `test_set_field_keeps_crlf_bom`, `test_set_field_conflict`, `test_review_groups_with_fixed_today`, `test_review_set_backs_up_first`, `test_review_relative_dates_month_end`.
- [ ] Commit `"Wiedervorlage im Kern: Feld im Kopf setzen, fällige Notizen"`

### Task 5: Wiedervorlage in der Oberfläche
**Dateien:** `app.js`, `app.css`, `index.html`; Test `tests/test_web_assets.py`
- Knopf „Wiedervorlage“ im Notizkopf mit Auswahl (V9), Anzeige des gesetzten Datums. Menü-Eintrag mit Zahl, Seite `#/wiedervorlage` (V10). Einstellung Feldname.
- [ ] **Tests:** `test_web_has_review_page` (Elemente vorhanden). Oberfläche per Playwright prüfen.
- [ ] Commit `"Wiedervorlage in der Oberfläche"`

### Task 6: PDF-Text auslesen
**Dateien:** `mac/Sources/main.swift`, neu `thebrain/pdftext.py`, `thebrain/indexer.py`; Tests `tests/test_pdftext.py`, `mac/smoke.sh`
- Hülle: Aufruf mit `--pdf-text <Datei>` startet kein Fenster, gibt `{"pages": ["…", …]}` aus und endet. Fehler → `{"error": "…"}`, Rückgabewert 1. Die Hülle setzt beim Start des Kerns `THEBRAIN_PDF_HELPER` auf ihren eigenen Pfad.
- `pdftext.update(home, vault_id, root, pdf_paths, runner)`: liest nur neue/geänderte PDFs (Pfad, Größe, Änderungszeit), Zeitlimit je Datei 30 s, Obergrenzen V12, entfernt Einträge gelöschter PDFs. Ohne Hilfsprogramm: nichts tun.
- [ ] **Tests:** mit Ersatz-Hilfsprogramm (kleines Python-Skript): `test_pdftext_only_changed`, `test_pdftext_removes_deleted`, `test_pdftext_helper_error_skips`, `test_pdftext_no_helper_noop`, `test_pdftext_size_limit`. Mac-Job: `smoke.sh` liest eine kleine Beispiel-PDF (im Test erzeugt) aus.
- [ ] Commit `"PDF-Text über die Hülle auslesen, Zwischenspeicher im Kern"`

### Task 7: PDF in der Suche
**Dateien:** `thebrain/store.py`, `thebrain/api.py`, `app.js`; Tests `tests/test_store.py`, `tests/test_api.py`
- Tabelle `pdf_fts(path, page, body)` in der Suchdatenbank, befüllt aus dem Zwischenspeicher. `search` liefert Notizen und PDF-Seiten gemischt, PDF mit `kind: "pdf"`, `page`.
- Oberfläche: Zeichen für PDF, „Seite N“, Klick öffnet im Standardprogramm (vorhandener Weg für Anhänge). Schalter je Tresor.
- [ ] **Tests:** `test_search_finds_pdf_page`, `test_search_pdf_switch_off`, `test_search_without_pdfs_unchanged`.
- [ ] Commit `"PDFs in der Suche"`

### Task 8: Update-Hinweis
**Dateien:** Neu `thebrain/update.py`; `api.py`, `server.py`, `state.py`, Oberfläche; Tests `tests/test_update.py`
- `check(home, current, fetch, clock)`: höchstens einmal je 24 h (Zeitpunkt in `ui-state.json`), `fetch` liefert JSON (Standard: urllib, Zeitlimit 10 s, Kopfzeile `User-Agent: TheBrain/<Version>`). Vergleich der Versionsnummern (`v0.10.0` > `v0.9.0`). Übersprungene Version gemerkt. Fehler → kein Hinweis.
- `GET /api/update` → `{"available": bool, "version", "url"}`. Oberfläche: Punkt am Profil, Hinweis in „Profil & Darstellung“, Schalter.
- [ ] **Tests:** `test_version_compare`, `test_check_once_per_day_with_fixed_clock`, `test_check_disabled`, `test_check_skipped_version`, `test_check_network_error_silent`, `test_url_must_be_github`.
- [ ] Commit `"Hinweis auf neue Versionen bei GitHub"`

### Task 9: Kleine Funktionen Teil 1 (K1, K3, K5, K8)
**Dateien:** `api.py`, `server.py`, `state.py`, `capture.py` oder neu in `api.py`, Oberfläche, `main.swift` (Menü ⌘D, ⌥⌘E, Zoom merken)
- K1 Tagesnotiz (V15): `POST /api/v/<id>/daily` legt an oder findet, Antwort Notiz-ID.
- K3 Zähler (V17): `tree`/`state` liefert Anzahl im Posteingang.
- K5 (V19): Zoom der Hülle in den Einstellungen der Hülle gemerkt; Schriftgröße Lesetext in `ui-state`.
- K8 (V22): `POST /api/v/<id>/open?id=` → `open <Pfad>`, Pfad geprüft wie bei „Im Finder zeigen“.
- [ ] **Tests:** `test_daily_creates_once`, `test_daily_uses_template`, `test_daily_with_fixed_date`, `test_inbox_count`, `test_open_in_editor_checked_path`.
- [ ] Commit `"Kleine Funktionen: Tagesnotiz, Posteingang-Zähler, Schriftgröße, Im Editor öffnen"`

### Task 10: Kleine Funktionen Teil 2 (K2, K4, K6, K7)
**Dateien:** `api.py`, `server.py`, Oberfläche
- K2 Aufgaben (V16): `GET /api/v/<id>/tasks`; Seite `#/aufgaben`, Klick springt zur Zeile.
- K4 (V18): Suchfeld in der Leseansicht, Hervorhebung nur in der Anzeige.
- K6 (V20): `GET /api/v/<id>/peek?id=` → Titel und Anfang (ohne Kopf, ohne Markdown-Zeichen).
- K7 (V21): `GET /api/v/<id>/recent?days=` sortiert nach `mtime`.
- [ ] **Tests:** `test_tasks_view`, `test_peek_strips_header`, `test_recent_days_with_fixed_now`. Oberfläche per Playwright.
- [ ] Commit `"Kleine Funktionen: Aufgaben, Suchen in der Notiz, Verweis-Vorschau, Zuletzt geändert"`

### Task 11: Hülle, Version, Anleitung
- [ ] Menüs: „Tagesnotiz“ ⌘D, „Im Editor öffnen“ ⌥⌘E, „Suchen in Notiz“ ⌘F, „Wiedervorlage“, „Sicherungen“ im Menü „Gehe zu“.
- [ ] `__version__ = "0.5.0"`, README: Sicherung, Wiedervorlage, PDF-Suche, Update-Hinweis, neue Schreibregeln (E3, E4), Kürzel.
- [ ] **Tests:** `test_version_is_0_5_0`. Übersetzen und Rauchtest im Mac-Job.
- [ ] Commit `"Hülle: neue Menüs; Version 0.5.0; Anleitung"`

---

## Nicht in Stufe 5
- Paperless-Anbindung (Stufe 6), dort auch Texterkennung für gescannte PDFs.
- Aufgaben abhaken aus der App heraus.
- Widerspruchserkennung.
- Automatisches Installieren von Updates.

## Abnahme Stufe 5 (auf dem Mac)
1. `sh mac/build.sh install`, App zeigt Version 0.5.0.
2. Planung → „An Claude Code übergeben“: Unter Sicherungen erscheint ein neuer Stand „vor Übergabe“. Claude eine Datei ändern lassen, dann Vergleich öffnen: Datei als geändert, Gegenüberstellung rot/grün.
3. Diese Datei zurückholen: Bestätigung erscheint, danach alter Inhalt, und ein weiterer Stand „vor Zurückholen“ ist da. Eine von Claude neu angelegte Datei bleibt erhalten.
4. Eine Datei in einem anderen Programm ändern, während der Vergleich offen ist, dann zurückholen: Meldung „inzwischen geändert“, nichts überschrieben.
5. Sicherungsordner im Finder zeigen: liegt in den App-Daten, nicht im Tresor; höchstens 10 Stände.
6. Wiedervorlage „morgen“ an einer Notiz setzen: Kopf zeigt `wiedervorlage: <Datum>`, sonst ist die Datei unverändert (z. B. mit `git diff` oder einem Vergleichsprogramm prüfen). Datum auf heute stellen: Zahl im Menü, Notiz unter „heute“. „Erledigt“ entfernt die Zeile.
7. PDF mit Text in den Tresor legen: nach wenigen Sekunden findet ⌘K ein Wort daraus mit „Seite N“, Klick öffnet Vorschau. Gescanntes PDF ohne Text: kein Fehler.
8. Update-Hinweis: Mit dem Tag v0.5.0 auf GitHub zeigt eine ältere Version (z. B. 0.4.0) den Punkt am Profil; „Überspringen“ blendet ihn aus. Schalter aus: keine Abfrage mehr.
9. Kleinigkeiten: ⌘D Tagesnotiz (zweimal: gleiche Datei), Zähler am Posteingang, Schriftgröße bleibt nach Neustart, ⌥⌘E öffnet den Editor, Seite Aufgaben, ⌘F in einer langen Notiz, Vorschau beim Darüberfahren über einen Verweis, Seite Zuletzt geändert.
