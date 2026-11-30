# The Brain 2.0 – Stufe 4: Vorplanung, Prompt-Generator und Alltagshilfen – Umsetzungsplan

> **Für ausführende Agenten:** Pflicht-Skill: superpowers:executing-plans. Schritte nutzen Checkboxen (`- [ ]`).

**Stand:** 30.11.2026, nachts ohne Rückfrage entworfen und umgesetzt (Sven hat das ausdrücklich freigegeben). Alle Punkte unter „Vorschläge“ sind **Vorschlag, von Sven zu bestätigen**.

**Ziel:** The Brain wird vom Lese- zum Arbeitswerkzeug. Man plant ein Vorhaben in Blöcken (Text, Überschriften, Screenshots per ⌘V, Tabellen), macht daraus mit einem Klick einen sauberen Prompt für Claude und legt auf Wunsch einen Projektordner mit CLAUDE.md und STATUS.md an. Dazu: Einrichtungs-Assistent für neue Tresore, Schnellerfassung mit globalem Kürzel, automatisches Neu-Einlesen und sieben kleine Funktionen.

**Architektur:** Wie bisher: Python-Kern (nur Standardbibliothek) liefert Daten und schreibt Dateien, die Web-Oberfläche zeigt nur an, die Swift-Hülle liefert Fenster, Kürzel und Zwischenablage. Neu ist eine **sichere Schreibschicht** (`vaultwrite.py`): Sie ist die einzige Stelle, die in einen Tresor schreibt.

**Grundlagen:**
- [Konzept](https://claude.ai/artifact/QtQXs5Nm6J9newZp6WyHnZ) (freigegeben 29.11.2026), Version 1 = Stufen 1–4
- Plan Stufe 3 im Repo (`docs/plans/2026-11-29-stufe-3-ueberblick.md`), Code auf Zweig `claude/project-thread-rxnpi5` (PR #3, v0.3.0)
- Inhalt von Stufe 4 entschieden am 29.11.2026 (siehe Projekt-Gedächtnis)

## Entscheidungen für Stufe 4 (von Sven, 29.11.2026)

| Nr. | Thema | Entscheidung |
|---|---|---|
| E1 | Vorplanung | Blöcke, Screenshots per ⌘V, Tabellen. Jede Planung ist eine Markdown-Datei mit Bilderordner daneben. |
| E2 | Prompt-Generator | Gliederung Ziel, Kontext, Aufgabe, Grenzen, Fertig wenn, Offene Punkte. Profile frei anpassbar, teils aus dem Tresor gefüllt (z. B. CLAUDE.md, STATUS.md). Ausgabe: Kopieren, Übergabe an das lokale Claude Code, wahlweise API. |
| E3 | API-Schlüssel | Nur im macOS-Schlüsselbund, nie in Dateien. |
| E4 | Projektordner | Vorschau vor dem Schreiben, geschrieben wird erst nach Klick. |
| E5 | Einrichtungs-Assistent | Ordnerstruktur aus einer Vorlage anlegen, CLAUDE.md schreiben, jeder Schritt kurz erklärt. |
| E6 | Schnellerfassung | Globales Kürzel, kleines Fenster, Text oder Screenshot landet im Posteingang des Tresors. |
| E7 | Neu-Einlesen | Automatisch bei Dateiänderungen. |
| E8 | Kleinigkeiten | Favoriten, zuletzt geöffnet, zufällige Notiz, Pfad oder Verweis kopieren, im Finder zeigen, Lesezeit und Wortzahl, Waisen-Liste. |
| E9 | Paperless | Nur vormerken, nicht bauen. |
| E10 | Rahmen | Nichts auf AI_OS zuschneiden. Nur Standardbibliothek, keine Fremdbibliotheken, kein Xcode. Tests unabhängig von Datum und Uhrzeit. |

## Vorschläge (nachts getroffen, **von Sven zu bestätigen**)

| Nr. | Frage | Vorschlag | Begründung |
|---|---|---|---|
| V1 | Darf die App jetzt in den Tresor schreiben? | Ja, aber eng: nur nach einem Klick, nur **neue** Dateien. Überschreiben nur bei Planungen, die die App selbst angelegt hat (Kennzeichen `typ: vorplanung` im Kopf), und nur, wenn die Datei seit dem Laden unverändert ist (sonst Meldung „Datei wurde inzwischen geändert“). Die App löscht nie etwas. | Vorplanung, Erfassen, Projektordner und Assistent gehen nicht ohne Schreiben. Die bisherige Regel „nur INDEX.md“ wird dadurch erweitert, Markdown bleibt die Wahrheit. |
| V2 | Wohin wird geschrieben? | Je Tresor einstellbar: **Posteingang**, **Vorplanung**, **Projekte**, **Vorlagen**. Standard: `Posteingang`, `Vorplanung`, `Projekte`, `Vorlagen`. Fehlt der Ordner, legt die App ihn beim ersten Schreiben an. | Allgemein für jeden Tresor. Für AI_OS stellst du `00 Posteingang`, `05 Vorplanung`, `10 Projekte`, `Vorlagen` ein. |
| V3 | Aufbau einer Planung | `Vorplanung/<Name>.md` mit Kopf (`titel`, `typ: vorplanung`, `erstellt`, `status: entwurf`) und Bildern in `Vorplanung/<Name>-bilder/`. Neue Planungen starten mit den sechs Abschnitten Ziel, Kontext, Aufgabe, Grenzen, Fertig wenn, Offene Punkte als Überschriften. | Der Prompt-Generator findet die Abschnitte an den Überschriften wieder. Die Datei bleibt normales Markdown, lesbar in jedem Programm. |
| V4 | Was ist ein Block? | Überschrift, Text (Markdown, auch Listen), Bild, Tabelle, Code. Blöcke trennt eine Leerzeile. Ein Textblock mit Leerzeilen wird beim nächsten Öffnen zu mehreren Blöcken. Sortieren per Ziehen oder mit ↑/↓. | Einfach, Markdown bleibt sauber, kein verstecktes Format. |
| V5 | Speichern der Planung | Automatisch 1,5 s nach der letzten Änderung und beim Verlassen. | Nichts geht verloren, kein Speichern-Knopf nötig. |
| V6 | Prompt-Profile | Liegen in den App-Daten (`profiles.json`), gelten für alle Tresore. Drei Startprofile: **Claude Code – Umsetzung**, **Claude – Planung**, **Kurz**. Je Profil: Name, Vorspann, Grenzen, „Fertig wenn“-Vorgaben, Quellen aus dem Tresor (Dateipfade, z. B. `CLAUDE.md`, `{projekt}/STATUS.md`), Schluss. | Frei anpassbar, nicht auf AI_OS zugeschnitten. |
| V7 | Übergabe an Claude Code | Die App schreibt den Prompt in die App-Daten und öffnet ein Terminal-Fenster im gewählten Ordner mit `claude "<Prompt>"`. Technisch über eine `.command`-Datei, die das Terminal ausführt. | Keine Freigabe für Automatisierung nötig, keine Fremdbibliothek. Läuft mit deinem Abo. |
| V8 | API-Weg | Optional. Schickt den fertigen Entwurf an die Claude-API mit der Bitte, ihn zu schärfen; das Ergebnis erscheint daneben und lässt sich übernehmen. Modell einstellbar, Standard `claude-sonnet-5-5`. Schlüssel über `/usr/bin/security` im Schlüsselbund (Eintrag „The Brain 2.0 – Claude API“). | Der Schlüssel wird nie in eine Datei oder ins Protokoll geschrieben. `security` ist von Apple und liest den Schlüssel ohne Rückfrage, weil es ihn selbst angelegt hat. |
| V9 | Projektordner | `Projekte/<Name>/` mit `CLAUDE.md`, `STATUS.md` und einer Kopie der Planung als `PLANUNG.md`. Liegen im Vorlagen-Ordner des Tresors `Projekt-CLAUDE.md` bzw. `Projekt-STATUS.md`, werden diese mit Platzhaltern (`{{titel}}`, `{{ziel}}`, `{{datum}}`, `{{aufgabe}}`) verwendet, sonst eingebaute Vorlagen. Skills zum Ankreuzen (eingebaute Vorschläge: Übergabe am Sitzungsende, Tests vor jedem Push, Einfache Sprache) landen in `.claude/skills/<name>/SKILL.md`. Gibt es den Ordner schon, wird nichts geschrieben. | „Die App schlägt vor, Sven wählt.“ Vorlagen aus dem Tresor haben Vorrang. |
| V10 | Assistent | Zwei Wege: **Neuen Tresor anlegen** (Ort wählen, Name eingeben) oder **vorhandenen Ordner einrichten**. Drei Vorlagen: **Second Brain** (Posteingang, Vorplanung, Projekte, Wissen mit Quellen und Wiki, Archiv, Vorlagen), **Einfach** (Posteingang, Notizen, Projekte, Archiv) und **Leer**. Danach CLAUDE.md-Vorschau zum Anpassen, dann Vorschau aller Ordner und Dateien, dann „Anlegen“. Vorhandenes wird nie überschrieben, nur ergänzt. Die Ordner-Einstellungen (V2) werden passend gesetzt. | Jeder Schritt hat einen Satz Erklärung. |
| V11 | Schnellerfassung | Kürzel **⌥⌘J** (global). Kleines schwebendes Fenster: Textfeld, Screenshot per ⌘V, Tresor-Auswahl, ⌘↩ legt ab, Esc schließt. Datei: `Posteingang/<JJJJ-MM-TT HHMM> <erste Wörter>.md`, Bilder in `…-bilder/`. In der Seitenleiste zusätzlich „Erfassen“. | ⌥⌘N ist im Finder belegt; ⌥⌘J kollidiert selten. |
| V12 | Automatisches Neu-Einlesen | Der Kern prüft alle 3 s die Änderungszeiten der Dateien (ohne Inhalte zu lesen). Ändert sich etwas und bleibt es eine Prüfung lang ruhig, liest er neu ein. Die Oberfläche merkt das und aktualisiert Baum und Überblick, aber nicht, während du eine Planung bearbeitest. Je Tresor abschaltbar. | Standardbibliothek kennt kein FSEvents; 3 s reichen. |
| V13 | Kleinigkeiten | Favoriten: Stern in der Notiz, Liste in der Seitenleiste. Zuletzt geöffnet: Liste in der Seitenleiste (bisher nur in der Suche). Zufällige Notiz: Knopf und Menü (⇧⌘R). Kopieren: „Pfad kopieren“ (voller Pfad) und „Verweis kopieren“ (`[[Name]]`). Im Finder zeigen. Lesezeit: Wortzahl / 200, aufgerundet. Waisen: eigene Seite „Waisen“ mit Notizen ohne Verweis darauf, Schalter „nur ganz ohne Verbindung“. | |
| V14 | Version | 0.4.0. Den Tag pushst du selbst. | wie bisher |

**Von Sven bestätigt (30.11.2026):** V8 mit Standardmodell `claude-opus-5-5` (statt `claude-sonnet-5-5`, in den Einstellungen änderbar). V12 mit Prüfung alle 4 s (statt 3 s). Alle übrigen Vorschläge V1–V14 am 30.11. angesehen und bestätigt. Second-Brain-Vorlage mit Nummern vor den Ordnern (00 Posteingang, 05 Vorplanung, 10 Projekte, 20 Wissen, 80 Archiv, 90 Vorlagen).

## Globale Vorgaben

- Python nur Standardbibliothek. Oberfläche ohne Fremdbibliotheken, ohne Build-Schritt, ohne Netzzugriff (Ausnahme: der optionale API-Aufruf läuft im Kern).
- Swift: weiter eine Quelldatei, gebaut mit `swiftc`, kein Xcode.
- Schreiben in den Tresor nur über `vaultwrite.py`, nur nach Klick, nie löschen, nie fremde Dateien überschreiben.
- Zugangsdaten nie in Dateien, nie im Protokoll, nie in Fehlermeldungen.
- Tests hängen nicht von Uhrzeit oder Datum ab: Uhr als Parameter, keine Zeitmessung als Testbedingung, kein `sleep` als Synchronisation.
- Keine persönlichen Pfade, Namen oder Regeln im Code, in Tests oder im Paket.
- Texte in Oberfläche, Meldungen und Commits auf Deutsch.
- Testbefehl: `python3 -m unittest discover -s tests -v`

## Prüfschwerpunkte

1. **Schreibschutz:** Kein Schreiben außerhalb des Tresors (`..`, absolute Pfade, Symlinks), kein Überschreiben fremder Dateien, Konflikt bei geänderter Planung. → Task 1, 5.
2. **Schlüssel:** taucht in keiner Datei, keinem Protokoll und keiner Antwort auf. → Task 7.
3. **Kommandozeile:** Pfade und Prompt in der `.command`-Datei sicher in Anführungszeichen. → Task 7.
4. **Ruhe:** Automatisches Einlesen liest keine Inhalte, nur Verzeichnisse; liest nicht ständig neu. → Task 3.

---

### Task 0: Plan ins Repo
- [ ] Plan nach `docs/plans/2026-11-30-stufe-4-vorplanung-prompt.md`. Commit `"Plan für Stufe 4"`.

### Task 1: Sichere Schreibschicht und Ordner-Einstellungen
**Dateien:** Neu `thebrain/vaultwrite.py`; `thebrain/config.py`, `thebrain/api.py`; Tests `tests/test_vaultwrite.py`, `tests/test_config.py`
- `check_rel(rel)`: NFC, kein `/` am Anfang, kein `\`, kein `..`, keine leeren Teile, keine Steuerzeichen, Teile nicht mit `.` beginnend außer `.claude`.
- `target(root, rel)`: echter Pfad im Tresor, kein Symlink auf dem Weg, `_inside`.
- `create_file(root, rel, data: bytes)`: legt Ordner an, schreibt atomar, scheitert mit `FileExistsError`, wenn es die Datei gibt (Prüfung über `os.link` einer Temp-Datei bzw. `O_EXCL`).
- `replace_file(root, rel, data, expected: str)`: nur wenn der Fingerabdruck (Größe + Änderungszeit in ns + SHA-256) noch `expected` ist, sonst `WriteConflict`.
- `fingerprint(path)`, `unique_name(root, folder, stem, ext)` („Name 2.md“ …).
- `VaultConfig` neu: `inbox_dir`, `plan_dir`, `project_dir`, `template_dir`, `watch: bool = True`. `update_vault` prüft die Ordner mit `check_rel`.
- [ ] **Tests:** `test_check_rel_rejects_bad`, `test_create_file_new_and_nested`, `test_create_file_never_overwrites`, `test_create_rejects_symlink_dir`, `test_replace_requires_same_fingerprint`, `test_unique_name_counts_up`, `test_update_vault_folders_validated`, `test_old_registry_gets_defaults`.
- [ ] Commit `"Sichere Schreibschicht und Ordner-Einstellungen je Tresor"`

### Task 2: Kleine Funktionen
**Dateien:** `thebrain/api.py`, `thebrain/server.py`, `thebrain/state.py`, Oberfläche; Tests `tests/test_api.py`, `tests/test_server.py`
- `note_view` liefert `words`, `minutes` (aufgerundet, mindestens 1), `abs_path`, `link` (`[[Name]]`, bei mehrdeutigem Namen `[[Pfad/Name]]`).
- `ui-state.json`: `favorites` je Tresor (höchstens 500, nur eingebundene Tresore).
- `POST /api/v/<id>/reveal?id=<Notiz>` → `revealer(path)` (Standard `open -R`), Pfad wie bei `note_view` geprüft.
- `GET /api/v/<id>/orphans` → `{"orphans": [{"id","title","out"}]}` sortiert.
- Oberfläche: Notizkopf mit Lesezeit/Wortzahl, Stern, „Pfad kopieren“, „Verweis kopieren“, „Im Finder zeigen“. Seitenleiste: Favoriten, Zuletzt geöffnet, Erfassen, Vorplanung, Waisen, Zufällige Notiz. Seite `#/waisen`.
- [ ] **Tests:** `test_note_view_words_minutes_link`, `test_link_ambiguous_uses_path`, `test_state_favorites_clean`, `test_reveal_calls_revealer_with_checked_path`, `test_reveal_rejects_unknown`, `test_orphans_view`.
- [ ] Commit `"Kleine Funktionen: Favoriten, Zuletzt, Zufall, Kopieren, Finder, Lesezeit, Waisen"`

### Task 3: Automatisches Neu-Einlesen
**Dateien:** Neu `thebrain/watch.py`; `server.py`, `api.py`, Oberfläche; Tests `tests/test_watch.py`
- `signature(root, exclude, extra)`: Hash über (Pfad, Größe, Änderungszeit) aller Notizen und Anhänge, nur `os.scandir`/`stat`.
- `Watcher(home, reindex, interval)`: `tick()` prüft alle Tresore mit `watch = True`; neu einlesen erst, wenn die Signatur sich geändert hat und beim nächsten `tick()` gleich bleibt. Läuft im Kern als Faden.
- `progress_view` liefert zusätzlich `gen` (zählt jedes erfolgreiche Einlesen). Die Oberfläche fragt alle 4 s (nur sichtbar) und lädt Baum und Überblick neu, wenn `gen` steigt.
- [ ] **Tests:** `test_signature_changes_on_edit_add_delete`, `test_signature_ignores_excluded`, `test_watcher_waits_for_quiet`, `test_watcher_skips_disabled`, `test_progress_has_generation`.
- [ ] Commit `"Automatisches Neu-Einlesen bei Dateiänderungen"`

### Task 4: Schnellerfassung
**Dateien:** Neu `thebrain/capture.py`; `api.py`, `server.py`, Oberfläche, Hülle; Tests `tests/test_capture.py`
- `capture(home, vid, text, images: list[bytes], now: datetime)` → schreibt `<inbox>/<JJJJ-MM-TT HHMM> <erste Wörter>.md` (Kopf: titel, erstellt, quelle: schnellerfassung) und Bilder (nur PNG/JPEG, je höchstens 10 MB) in `<Name>-bilder/bild-1.png`. Leerer Text ohne Bild → Fehler.
- `POST /api/v/<id>/capture` mit JSON `{text, images: [base64]}`, Grenze 25 MB für diese Route.
- Oberfläche `#/erfassen` (auch als kleines Fenster mit `?klein`).
- Hülle: globales Kürzel ⌥⌘J öffnet ein schwebendes Fenster mit derselben Oberfläche; Esc schließt.
- [ ] **Tests:** `test_capture_text_file_name_and_frontmatter`, `test_capture_with_image`, `test_capture_name_collision`, `test_capture_rejects_empty_and_bad_image`, `test_capture_route`.
- [ ] Commit `"Schnellerfassung in den Posteingang"`

### Task 5: Vorplanung im Kern
**Dateien:** Neu `thebrain/plans.py`; `api.py`, `server.py`; Tests `tests/test_plans.py`
- `parse_blocks(body) -> list[{"type","text"} | {"type":"table","rows"}]`, `serialize(blocks) -> str`; Tabellen-Zellen mit `|` werden escaped.
- API: `GET /plans` (Liste), `POST /plans` (neu, mit Abschnitten), `GET /plan?id=` (Blöcke + Fingerabdruck), `PUT /plan?id=` (Blöcke + Fingerabdruck → neuer Fingerabdruck oder 409), `PUT /plan/image?id=` (PNG/JPEG roh → Name), `GET /plan/image?id=&name=`.
- [ ] **Tests:** `test_roundtrip_blocks`, `test_table_escaping`, `test_code_block_with_blank_lines`, `test_new_plan_has_sections`, `test_save_conflict_409`, `test_only_own_plans_writable`, `test_plan_image_upload_and_get`, `test_plan_image_name_checked`.
- [ ] Commit `"Vorplanung im Kern: Blöcke, Bilder, Speichern mit Konfliktprüfung"`

### Task 6: Vorplanung in der Oberfläche
- Seite `#/vorplanung` (Liste, „Neue Planung“), Editor `#/vorplanung/<id>`: Blöcke mit Ziehgriff, ↑/↓, Löschen, „+ Block“ (Text, Überschrift, Tabelle, Code), ⌘V fügt Screenshots als Bild-Block ein, Tabellen als Gitter mit Zeile/Spalte hinzufügen. Automatisch speichern (V5).
- [ ] **Tests:** `test_web_assets` erweitert. Sichtprüfung mit Playwright (eigene Kontrolle).
- [ ] Commit `"Vorplanung in der Oberfläche"`

### Task 7: Prompt-Generator im Kern
**Dateien:** Neu `thebrain/prompt.py`, `thebrain/keychain.py`, `thebrain/claude_api.py`; Tests `tests/test_prompt.py`, `tests/test_keychain.py`
- Profile: `load_profiles(home)`, `save_profiles(home, list)` mit Prüfung; Startprofile.
- `build_prompt(plan_blocks, profile, sources) -> str` mit den sechs Abschnitten in fester Reihenfolge; unbekannte Überschriften gehen in „Kontext“; Bilder als Pfadliste.
- Quellen aus dem Tresor (`{projekt}` wird ersetzt), je höchstens 20.000 Zeichen.
- `handoff_command(folder, prompt_file) -> str` (mit `shlex.quote`) und `handoff(…, runner)` → `.command`-Datei in den App-Daten, `open -a Terminal`.
- Schlüsselbund über `security` (Runner als Parameter): `set_key`, `has_key`, `delete_key`, `get_key`. Schlüssel nur `[A-Za-z0-9_-]{20,300}`.
- API-Aufruf mit `urllib`, Schlüssel nur im Kopf der Anfrage; Antworttext zurück; Fehler ohne Schlüssel.
- [ ] **Tests:** `test_prompt_sections_order`, `test_unknown_heading_goes_to_context`, `test_sources_filled_and_truncated`, `test_missing_source_noted`, `test_profiles_validation`, `test_handoff_command_quotes`, `test_keychain_uses_stdin_not_argv`, `test_key_format_checked`, `test_key_never_in_response_or_log`, `test_api_request_built_without_network`.
- [ ] Commit `"Prompt-Generator im Kern: Profile, Quellen, Übergabe an Claude Code, Schlüsselbund"`

### Task 8: Prompt-Generator in der Oberfläche
- Im Planungs-Editor Knopf „Prompt erzeugen“ → Seite mit Profil-Auswahl, Vorschau, „Kopieren“, „An Claude Code übergeben“ (Ordner: Projektordner oder Tresor), „Mit Claude schärfen (API)“.
- Einstellungen → „Prompt-Profile“: Profile anlegen, ändern, löschen; API-Schlüssel eintragen/entfernen (nur Status sichtbar), Modell.
- [ ] Commit `"Prompt-Generator in der Oberfläche und Einstellungen für Profile"`

### Task 9: Projektordner aus einer Planung
**Dateien:** Neu `thebrain/project.py`; `api.py`, `server.py`, Oberfläche; Tests `tests/test_project.py`
- `project_preview(home, vid, plan_id, name, skills) -> {"folder", "files": [{"path","content"}]}`; `project_create(...)` schreibt alles oder nichts.
- [ ] **Tests:** `test_preview_uses_builtin_templates`, `test_preview_uses_vault_templates`, `test_create_writes_all`, `test_create_refuses_existing_folder`, `test_skill_names_checked`.
- [ ] Commit `"Projektordner aus einer Planung mit Vorschau"`

### Task 10: Einrichtungs-Assistent
**Dateien:** Neu `thebrain/setup.py`; `api.py`, `server.py`, Oberfläche; Tests `tests/test_setup.py`
- Vorlagen (V10), `setup_preview(path_or_parent, name, template, claude_md)`, `setup_apply(...)` → legt fehlende Ordner und Dateien an, bindet ein, setzt Ordner-Einstellungen.
- [ ] **Tests:** `test_templates_listed`, `test_preview_new_folder`, `test_apply_creates_and_registers`, `test_apply_keeps_existing_files`, `test_new_name_checked`.
- [ ] Commit `"Einrichtungs-Assistent für Tresore"`

### Task 11: Hülle, Version, Anleitung
- Hülle: Erfassen-Fenster (⌥⌘J), Menüs (Neue Planung ⌘N, Erfassen, Zufällige Notiz ⇧⌘R), Kopieren über `NSPasteboard`, gezogene Dateien (keine Ordner) gehen an die Webansicht (für Bilder in der Planung).
- `__version__ = "0.4.0"`, README-Abschnitt Stufe 4.
- [ ] **Tests:** `test_version_is_0_4_0`. Übersetzen und Start prüft der Mac-Job.
- [ ] Commit `"Hülle: Erfassen-Fenster, Menüs, Zwischenablage; Version 0.4.0; Anleitung"`

---

## Nicht in Stufe 4
- Paperless-Anbindung (vorgemerkt, Platzhalter in den Schichten bleibt).
- Widerspruchserkennung, Kommentieren mit Vorher/Nachher (nach Version 1).
- Update-Hinweis, Sicherung vor Claude-Änderung, Wiedervorlage, PDF-Suche (nach Version 1).

## Abnahme Stufe 4 (auf dem Mac)
1. `sh mac/build.sh install`, App zeigt Version 0.4.0.
2. Einstellungen → Tresor: Ordner für Posteingang, Vorplanung, Projekte, Vorlagen auf die AI_OS-Namen stellen.
3. ⌥⌘J aus einem anderen Programm: kleines Fenster, Text tippen, Screenshot mit ⌘V, ⌘↩. Datei liegt im Posteingang, Bild daneben, Notiz erscheint nach wenigen Sekunden in der Seitenleiste.
4. Vorplanung → Neue Planung: sechs Abschnitte sind da. Text, Tabelle und Screenshot einfügen, Blöcke verschieben. Datei im Finder öffnen: sauberes Markdown, Bilder im Ordner daneben.
5. Dieselbe Planung in einem anderen Programm ändern und dann in der App weiterschreiben: Meldung „Datei wurde inzwischen geändert“, nichts geht verloren.
6. Prompt erzeugen mit jedem der drei Profile, Kopieren, in Claude einfügen. „An Claude Code übergeben“: Terminal öffnet sich im richtigen Ordner und Claude Code startet mit dem Prompt.
7. Profil ändern (z. B. Quelle `CLAUDE.md` hinzufügen): Inhalt erscheint im Kontext.
8. API-Schlüssel eintragen (optional): Schlüsselbundverwaltung zeigt „The Brain 2.0 – Claude API“, in den App-Daten steht nichts davon. „Mit Claude schärfen“ liefert eine Antwort.
9. Projektordner aus der Planung: Vorschau zeigt alle Dateien, erst „Anlegen“ schreibt. Zweiter Versuch mit gleichem Namen wird abgelehnt.
10. Einrichtungs-Assistent: neuen Test-Tresor auf dem Schreibtisch anlegen (Vorlage „Second Brain“), Ordner und CLAUDE.md sind da, Tresor ist eingebunden.
11. Kleinigkeiten: Stern setzen (Favoriten in der Seitenleiste), Zuletzt geöffnet, Zufällige Notiz (⇧⌘R), Pfad und Verweis kopieren, Im Finder zeigen, Lesezeit im Notizkopf, Seite „Waisen“.
12. Eine Notiz im Finder umbenennen: nach wenigen Sekunden ist sie in der App unter dem neuen Namen da, ohne ⌘R.
