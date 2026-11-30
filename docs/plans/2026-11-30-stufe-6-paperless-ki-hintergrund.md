# The Brain 2.0 – Stufe 6: Paperless, Eintrag mit KI einarbeiten, Claude im Hintergrund – Umsetzungsplan

> **Für ausführende Agenten:** Pflicht-Skill: superpowers:executing-plans. Schritte nutzen Checkboxen (`- [ ]`). Für den API-Weg in Task 2 den Skill `claude-api` laden.

**Stand:** 30.11.2026, Thread „Stufe 6 planen: Paperless und KI-Einarbeiten“. Sven hat die sieben Fragen am 30.11.2026 mit „alles wie empfohlen“ beantwortet (Tabelle „Entscheidungen“). Die Vorschläge V1–V30 und K1–K9 hat Sven am 30.11.2026 alle bestätigt.

**Ziel:** The Brain findet und zeigt Dokumente aus Paperless-ngx, erkennt Text in gescannten PDFs und Bildern im Tresor, nimmt einen kurzen Eintrag entgegen und lässt ihn von der KI sauber in eine Notiz einfügen (Vorher/Nachher, dann Übernehmen). Aufträge an Claude Code laufen wahlweise unsichtbar im Hintergrund, mit Anzeige in der App, festen Rechten und Rückfragen in der App statt im Terminal. Dazu neun kleine Funktionen (K1–K9).

**Architektur:** Wie bisher: Python-Kern (nur Standardbibliothek) liest, sucht, schreibt und spricht mit Paperless und Claude Code; die Web-Oberfläche zeigt nur an; die Swift-Hülle liefert Fenster, Menüs, PDF-Text und jetzt auch Texterkennung (Apple Vision). Neu im Kern: `claude_code.py` (Claude Code finden und aufrufen), `entry.py` (Eintrag einarbeiten), `runs.py` (Hintergrund-Läufe), `paperless.py` (Paperless-Zugriff). `keychain.py` wird für mehrere Einträge verallgemeinert. Schreiben in den Tresor weiter nur über `vaultwrite.py`.

**Grundlagen:**
- [Konzept](https://claude.ai/artifact/QtQXs5Nm6J9newZp6WyHnZ) (freigegeben 29.11.2026): KI standardmäßig über lokales Claude Code (Abo), API wählbar; Schlüssel nur im Schlüsselbund.
- Stand `main` = v0.5.0 (cda8bd2), 392 Tests. Bericht und Abnahme Stufe 5: `stufe-5-bericht.md`, `stufe-5-abnahme.md` (Befunde B4, B5).
- Paperless bei Sven (gelesen 30.11.2026): Version 3.3.0, API-Version 10, Docker auf dem NAS, nur im Heimnetz per HTTP, rund 1.140 Dokumente (fast alle PDF, alle schon mit Texterkennung). Die Adresse steht nur in Svens Einstellungen, nie im Code.
- Claude Code (geprüft mit 2.1.x): `-p`, `--output-format json|stream-json`, `--verbose`, `--tools`, `--allowedTools`, `--permission-mode`, `--permission-prompts none`, `--json-schema`, `--resume`, `--model`, `--no-session-persistence`. **Nicht** `--bare` verwenden: dann gilt die Abo-Anmeldung nicht.

## Entscheidungen für Stufe 6 (von Sven, 30.11.2026)

| Nr. | Thema | Entscheidung |
|---|---|---|
| E1 | Umfang | Paperless (Suche, Anzeigen), Texterkennung für Scans, „Eintrag mit KI einarbeiten“ (B4), „Im Hintergrund ausführen“ (B5, Terminal bleibt als Wahl), K1–K9. |
| E2 | Texterkennung | Lokal mit Apples Texterkennung (Vision) in der Hülle. Kein Hochladen zu Paperless. |
| E3 | Paperless-Suche | Live bei Paperless abfragen, eigene Gruppe in ⌘K. Keine lokale Kopie. (Unterwegs ohne Heimnetz gibt es dann keine Paperless-Treffer; die Frage „brauchst du das unterwegs?“ ist offen geblieben, lokale Kopie wäre ein späterer Ausbau.) |
| E4 | Schreiben nach Paperless | In Stufe 6 nur lesen. |
| E5 | KI beim Einarbeiten | Darf **nur einfügen**: Die KI liefert „nach Zeile N einfügen“, bestehende Zeilen bleiben garantiert gleich. Standard Claude Code (Abo), API wählbar. |
| E6 | Rechte im Hintergrund | Drei Stufen, je Übergabe wählbar: „Nur lesen“, „Notizen bearbeiten“ (Standard), „Mit Befehlen“. Alles darüber hinaus wird ohne Rückfrage abgelehnt. |
| E7 | Beenden während eines Laufs | App fragt nach und bricht den Lauf dann ab. Immer nur ein Lauf gleichzeitig. |
| E8 | Kleine Funktionen | K1–K9 alle. |
| E9 | Zugangsdaten | Paperless-Token im Schlüsselbund, nie in Dateien, Protokoll, Antworten an die Oberfläche oder Fehlermeldungen. |
| E10 | Rahmen (weiter gültig) | Nichts auf AI_OS zuschneiden, Paperless ist abschaltbar und standardmäßig aus. Nur Standardbibliothek, kein Xcode. Tests unabhängig von Datum und Uhrzeit, kein Netz in Tests. |

## Vorschläge (von Sven bestätigt am 30.11.2026)

### Claude Code allgemein

| Nr. | Frage | Vorschlag | Begründung |
|---|---|---|---|
| V1 | Wie findet die App `claude`? | Reihenfolge: Pfad aus den Einstellungen, dann `~/.local/bin/claude`, `/opt/homebrew/bin/claude`, `/usr/local/bin/claude`, zuletzt `/bin/zsh -lc 'command -v claude'`. Ergebnis wird gemerkt. Einstellungen → Claude Code: Pfad, erkannte Version, Knopf „Prüfen“. | Apps vom Dock haben nicht den PATH des Terminals. |
| V2 | Wie geht der Auftrag an Claude Code? | Immer über die Standardeingabe, nie als Teil der Befehlszeile (dort wäre er für andere Programme sichtbar und in der Länge begrenzt). Gestartet im Tresor- bzw. Projektordner, eigene Prozessgruppe, Umgebung ohne `THEBRAIN_TOKEN`. | Sicher und ohne Längenproblem. |

### Eintrag mit KI einarbeiten (B4)

| Nr. | Frage | Vorschlag | Begründung |
|---|---|---|---|
| V3 | Wo? | Knopf „Eintrag“ im Notizkopf jeder Notiz und ⌘⇧E. Öffnet unter dem Kopf ein Feld mit Schalter „Uhrzeit voranstellen“ (K6) und zwei Knöpfen: **„Mit KI einarbeiten“** (⌘↩) und **„Unten anhängen“**. | Gilt für jede Notiz, nicht nur die Tagesnotiz. |
| V4 | Unten anhängen | Ohne KI: Text als neuer Absatz ans Ende, mit K6 als `HH:MM – Text`. Schreibt sofort (der Klick ist die Freigabe), vorher Einzelsicherung, Schutz über Fingerabdruck. | Schneller Weg ohne Wartezeit. |
| V5 | Was bekommt die KI? | Die Notiz mit Zeilennummern, den Eintrag und die Regeln des Tresors: die nächstgelegene `CLAUDE.md` und `AGENTS.md` vom Ordner der Notiz aufwärts bis zur Tresor-Wurzel (je höchstens 20 KB). Obergrenze Notiz 100 KB, Eintrag 10.000 Zeichen. | Gleiche Regeln für Claude Code und API. |
| V6 | Was liefert die KI? | Nur JSON: `{"einfuegungen": [{"nach_zeile": N, "text": "…"}], "hinweis": "…"}`. `nach_zeile` 0 = ganz oben (aber nach dem Kopf), höchstens 5 Einfügungen. Der Kern prüft Zeilennummern und Länge, fügt von unten nach oben ein, Zeilenenden und BOM bleiben. Einfügen in den Kopf (zwischen `---`) wird abgelehnt. | Setzt E5 technisch durch: bestehende Zeilen können sich nicht ändern. |
| V7 | Aufruf Claude Code | `claude -p --output-format json --json-schema <Schema> --tools "" --no-session-persistence --permission-prompts none`, im Ordner der Notiz. Zeitlimit 180 s, Knopf „Abbrechen“. | Keine Werkzeuge: Claude kann nichts selbst ändern, die App schreibt. |
| V8 | Aufruf API | Wie „Mit Claude schärfen“: Schlüssel aus dem Schlüsselbund, eingestelltes Modell (Standard `claude-opus-5-5`), Antwort als strukturierte Ausgabe nach demselben Schema. Wahl in Einstellungen → Claude Code: „KI für Einträge: Claude Code / Claude API“. Fehlt Claude Code, bietet die App die API an (wenn ein Schlüssel da ist). | Konzept: Claude Code Standard, API wählbar. |
| V9 | Vorher/Nachher | Gegenüberstellung wie bei den Sicherungen (grün neu), darunter der „hinweis“ der KI. Knöpfe **Übernehmen**, **Nochmal** (Eintrag änderbar), **Verwerfen**. Übernehmen: Einzelsicherung, dann `replace_file` mit dem Fingerabdruck vom Zeitpunkt des Vorschlags. Hat sich die Notiz inzwischen geändert: Meldung, nichts geschrieben. | Leitsatz: Der Mensch entscheidet. |
| V10 | Vorschlag merken | Der Vorschlag liegt 30 Minuten im Speicher des Kerns (Kennung, alter Fingerabdruck, neuer Text). Die Oberfläche schickt beim Übernehmen nur Kennung und Fingerabdruck. | Die Oberfläche kann keinen fremden Text unterschieben. |

### Im Hintergrund ausführen (B5)

| Nr. | Frage | Vorschlag | Begründung |
|---|---|---|---|
| V11 | Wo wählt man? | Im Übergabe-Fenster der Vorplanung: „Im Terminal“ oder „Im Hintergrund“, dazu die Rechte-Stufe. Letzte Wahl wird gemerkt. | Terminal bleibt als Wahl. |
| V12 | Rechte-Stufen | **Nur lesen:** Werkzeuge `Read, Glob, Grep`. **Notizen bearbeiten:** zusätzlich `Edit, Write`, Modus `acceptEdits` (Änderungen nur im Startordner). **Mit Befehlen:** zusätzlich `Bash`, Modus `auto` (Claude prüft riskante Befehle selbst; ist `auto` nicht verfügbar, dann `acceptEdits` mit `Bash` erlaubt und deutlichem Hinweis). Immer `--permission-prompts none`: Was eine Rückfrage bräuchte, wird abgelehnt. Kein Web-Zugriff in keiner Stufe. | E6. Abgelehntes erscheint am Ende in der Anzeige. |
| V13 | Aufruf | `claude -p --output-format stream-json --verbose --tools <Stufe> --allowedTools <Stufe> --permission-mode <Stufe> --permission-prompts none`, Auftrag über die Standardeingabe. An den Auftrag hängt die App an: „Du läufst ohne Rückfragemöglichkeit. Triff vernünftige Annahmen und liste offene Fragen am Ende unter ‚Offene Fragen‘ auf.“ | So kommen Rückfragen in die App statt ins Terminal. |
| V14 | Sicherung | Wie beim Terminal (Stufe 5): vor dem Start ein Stand „vor Lauf: <Titel>“, auch Nachfrage über der Obergrenze. | Vorher/Nachher und Zurückholen funktionieren unverändert. |
| V15 | Anzeige | Seite `#/lauf/<id>`: oben Status (läuft, fertig, Fehler, abgebrochen), Dauer, Ordner, Rechte. Darunter laufend Claudes Text und kurze Zeilen für Werkzeuge („liest X“, „ändert Y“). Am Ende: Ergebnis, Liste geänderter Dateien, abgelehnte Aktionen, Knöpfe **Vorher/Nachher ansehen** (Sicherung vergleichen), **Im Terminal fortsetzen** (K7). Unten links in der Seitenleiste ein kleiner Hinweis „Claude arbeitet …“, solange ein Lauf aktiv ist. Die Oberfläche fragt jede Sekunde nach neuen Ereignissen. | Ruhig, aber jederzeit sichtbar. |
| V16 | Antworten und weiter | Nach dem Ende ein Feld „Antwort oder weiterer Auftrag“. Senden startet einen neuen Lauf in derselben Claude-Sitzung (`--resume <Sitzung>`), mit denselben Rechten und neuer Sicherung. | Erfüllt „lieber eine Frage in der App“. |
| V17 | Grenzen | Ein Lauf gleichzeitig (über alle Tresore). Höchstdauer 30 Minuten (einstellbar 5–120), danach Abbruch. Abbrechen: SIGTERM an die Prozessgruppe, nach 5 s SIGKILL. | E7, schützt vor hängenden Läufen. |
| V18 | Beenden der App | Die Hülle fragt den Kern beim Beenden; läuft etwas, erscheint „Claude arbeitet noch. Lauf abbrechen und beenden?“ (Abbrechen / Beenden). Endet der Kern trotzdem (Absturz), beendet er vorher den Lauf. | E7. |
| V19 | Protokoll | Ereignisse je Lauf in den App-Daten `laeufe/<id>.jsonl` (Ordner `0700`, Dateien `0600`), die letzten 20 bleiben. Nie im Tresor. | Grundlage für K9, kein iCloud-Verkehr. |

### Paperless

| Nr. | Frage | Vorschlag | Begründung |
|---|---|---|---|
| V20 | Einstellungen | Einstellungen → Paperless: Schalter (Standard aus), Adresse (z. B. `http://nas.local:8000`), Token (geht sofort in den Schlüsselbund, Dienst „The Brain 2.0 – Paperless“), Knopf „Verbindung prüfen“ (zeigt Version und Zahl der Dokumente). Adresse in `paperless.json` in den App-Daten. | Wie beim API-Schlüssel. |
| V21 | HTTP ohne Verschlüsselung | Erlaubt nur für Adressen im Heimnetz (`localhost`, `*.local`, 10.x, 172.16–31.x, 192.168.x). Andere Adressen nur mit `https`. Hinweis in den Einstellungen: „Im Heimnetz geht der Token unverschlüsselt über das Netz.“ | Dein Paperless läuft per HTTP im Heimnetz. |
| V22 | Wer spricht mit Paperless? | Nur der Kern (`Authorization: Token …`). Die Oberfläche bekommt nie Token oder Adresse mit Token, auch Vorschau und Bilder laufen über den Kern. Zeitlimit 5 s (Suche 3 s), Fehler still mit Hinweis „Paperless nicht erreichbar“. | E9. |
| V23 | Suche | ⌘K zeigt zuerst die Notizen, die Paperless-Treffer kommen danach als eigene Gruppe (höchstens 5, mit Datum, Korrespondent, Textausschnitt). Darunter „Alle Treffer in Paperless“. Abfrage `GET /api/documents/?query=…`, erst ab 3 Zeichen und nach 300 ms Tipp-Pause. | E3, Notizsuche bleibt sofort. |
| V24 | Seite Paperless | Eintrag „Paperless“ in der Seitenleiste mit Zahl im Posteingang (K3). Seite `#/paperless`: Suchfeld, Trefferliste (25 je Seite, weiterblättern), ohne Suche die Dokumente im Paperless-Posteingang. | Ein Ort für alles aus Paperless. |
| V25 | Dokument anzeigen | Seite `#/paperless/<id>`: links Titel, Datum, Korrespondent, Dokumenttyp, Tags, ASN und Paperless-Notizen; rechts die Vorschau (archivierte PDF mit Textebene) direkt in der App. Reiter „Erkannter Text“. Knöpfe **In Paperless öffnen** (Browser), **In Vorschau öffnen** (Datei in einen Zwischenspeicher der App-Daten, höchstens 200 MB, älteste fallen weg), **Verweis kopieren** (K5), darunter **Ähnliche Dokumente** (K4). | Lesen in der App wie bei Notizen. |

### Texterkennung (E2)

| Nr. | Frage | Vorschlag | Begründung |
|---|---|---|---|
| V26 | Wie? | Die Hülle bekommt `--ocr`: `TheBrain --pdf-text <Datei> --ocr` erkennt Seiten ohne Textebene (weniger als 20 Zeichen) per Vision (`VNRecognizeTextRequest`, genau, Sprachen de-DE und en-US). Seite wird dafür mit 2-facher Auflösung gezeichnet. Ausgabe wie bisher, dazu `"ocr": [Seitennummern]`. | Kein Fremdwerkzeug, funktioniert auch bei deinem Bruder. |
| V27 | Grenzen | Texterkennung höchstens 50 Seiten je PDF, Zeitlimit je Datei 120 s, immer nur eine Datei gleichzeitig, nach dem normalen PDF-Auslesen. Schalter „Text in Scans erkennen“ je Tresor, Standard an. | Hält den Mac ruhig. |
| V28 | Zwischenspeicher | Gleiche Datenbank wie in Stufe 5, neues Feld „Texterkennung-Version“. Bisher als leer gespeicherte Scans werden einmal neu gelesen. Treffer zeigen „Seite N · erkannt“. | Kein doppelter Speicher. |

### Sonstiges

| Nr. | Frage | Vorschlag | Begründung |
|---|---|---|---|
| V29 | Anbindungen-Übersicht | Die Seite mit den Anbindungen zeigt jetzt den echten Stand von Claude Code (gefunden, Version) und Paperless (aus, erreichbar, nicht erreichbar). | Bisher „für später vorgemerkt“. |
| V30 | Version | 0.6.0. Den Tag pushst du selbst. | wie bisher |

### Kleine Funktionen

| Nr. | Funktion | Vorschlag |
|---|---|---|
| K1 | Text in Bildern durchsuchen | PNG und JPEG im Tresor laufen durch dieselbe Texterkennung (`TheBrain --image-text <Datei>`), Treffer in ⌘K mit Bild-Zeichen. Klick öffnet die Notiz, die das Bild einbindet (falls bekannt), sonst das Bild in Vorschau. Gleicher Schalter wie V27. Bilder unter 30 KB werden übersprungen (meist Symbole). |
| K2 | Aufgaben abhaken | Auf der Seite Aufgaben und in der Leseansicht: Klick auf das Kästchen ändert `- [ ]` zu `- [x]` in genau dieser Zeile (`vaultwrite.set_task_done`, Fingerabdruck, Einzelsicherung). Nur abhaken, nicht zurück. |
| K3 | Paperless-Posteingang | Zahl der Dokumente im Paperless-Posteingang neben dem Eintrag „Paperless“ (alle 5 Minuten aktualisiert, nur wenn Paperless an ist). |
| K4 | Ähnliche Dokumente | In der Dokumentansicht bis zu 5 ähnliche Dokumente (`more_like_id`). |
| K5 | Paperless-Verweise | Links in Notizen auf `<Paperless-Adresse>/documents/<id>…` öffnen sich in der App. „Verweis kopieren“ legt `[Titel](<Adresse>/documents/<id>/details)` in die Zwischenablage (lesbar auch in jedem anderen Programm). |
| K6 | Uhrzeit voranstellen | Schalter im Eintrag-Feld, gemerkt; bei Tagesnotizen standardmäßig an. |
| K7 | Im Terminal fortsetzen | Nach einem Hintergrund-Lauf öffnet das Terminal `claude --resume <Sitzung>` im selben Ordner (gleiche .command-Technik wie bisher). |
| K8 | Mitteilung bei Ende | Ist die App nicht vorne, hüpft das Dock-Symbol einmal und zeigt eine Marke; dazu eine Mitteilung von macOS, wenn erlaubt (Schalter in Einstellungen, Standard an). |
| K9 | Seite „Läufe“ | Die letzten 20 Hintergrund-Läufe mit Titel, Zeit, Dauer, Status und Link zu Lauf und Sicherung. Menü „Gehe zu“ → Läufe. |

## Globale Vorgaben

- Python nur Standardbibliothek. Oberfläche ohne Fremdbibliotheken, ohne Build-Schritt, ohne eigenen Netzzugriff (Netz nur im Kern: API, Versionsprüfung, Paperless).
- Swift: weiter eine Quelldatei, gebaut mit `swiftc`, kein Xcode. Vision und PDFKit sind Teil von macOS.
- Schreiben in den Tresor nur über `vaultwrite.py`, nur nach Klick, nie löschen. Neu erlaubt: Einfügen eines Eintrags (V4, V9) und Abhaken einer Aufgabe (K2), beide nur mit Fingerabdruck und vorheriger Einzelsicherung. Hintergrund-Läufe schreiben über Claude Code selbst, darum vorher die Sicherung (V14).
- Zugangsdaten nie in Dateien, nie im Protokoll, nie in Fehlermeldungen, nie in Antworten an die Oberfläche. Fehlermeldungen von Paperless werden vor der Weitergabe gekürzt und vom Token bereinigt.
- Tests hängen nicht von Uhrzeit oder Datum ab: „jetzt“ kommt als Parameter (Uhr-Objekt), kein `sleep` zur Synchronisation, kein Netz in Tests (Paperless über austauschbare Abruf-Funktion), Claude Code über ein kleines Ersatz-Skript in Python, das feste Ereignisse ausgibt. Auf das Ende eines Prozesses wird mit `wait()` gewartet, nicht mit Pausen.
- Keine persönlichen Pfade, Namen, Adressen oder Regeln im Code, in Tests oder im Paket.
- Texte in Oberfläche, Meldungen und Commits auf Deutsch.
- Testbefehl: `python3 -m unittest discover -s tests -v`

## Prüfschwerpunkte

1. **Nur einfügen:** Nach dem Einarbeiten sind alle alten Zeilen byteweise unverändert und in derselben Reihenfolge; ungültige Antworten der KI (Zeile außerhalb, Kopf, zu lang, kein JSON) führen zu einer Meldung, nie zu einer Änderung. → Task 2.
2. **Rechte im Hintergrund:** Die Befehlszeile je Stufe ist genau festgelegt (Test vergleicht die Liste), `--permission-prompts none` fehlt nie, nie `--dangerously-skip-permissions` oder `bypassPermissions`. → Task 4.
3. **Ein Lauf, sauber beendet:** zweiter Start wird abgelehnt; Abbrechen, Zeitüberschreitung und Ende des Kerns beenden die ganze Prozessgruppe. → Task 4, 5.
4. **Token bleibt im Kern:** kein Token in Antworten, Protokoll, Fehlermeldungen, Verweisen oder Zwischenspeicher-Dateinamen; HTTP nur im Heimnetz. → Task 6.
5. **Paperless stört nie:** ausgeschaltet oder nicht erreichbar → Notizsuche und App laufen unverändert, keine Wartezeit für die Notiztreffer. → Task 7.
6. **Texterkennung blockiert nicht:** läuft nachrangig, mit Grenzen; Fehler werden gemerkt, nicht wiederholt. → Task 9.

---

### Task 0: Plan ins Repo
- [ ] Plan nach `docs/plans/2026-11-30-stufe-6-paperless-ki-hintergrund.md`. Commit `"Plan für Stufe 6"`.

### Task 1: Claude Code als Baustein
**Dateien:** Neu `thebrain/claude_code.py`; `thebrain/config.py` (globale Einstellungen) oder neu `thebrain/settings.py`; Tests `tests/test_claude_code.py`, `tests/fake_claude.py`
- Erst die Schalter mit `claude --help` der installierten Version abgleichen und Abweichungen im Bericht nennen (vor allem Feldname der strukturierten Ausgabe in `--output-format json` und Ereignisarten in `stream-json`).
- `find_claude(settings, which, runner)` nach V1. `version(path, runner)`.
- `run_json(path, cwd, prompt, args, timeout, popen)` → Ergebnis-Objekt; `start_stream(path, cwd, prompt, args, popen)` → Prozess mit eigener Prozessgruppe; Auftrag über die Standardeingabe; Umgebung ohne `THEBRAIN_TOKEN`, PATH ergänzt.
- `parse_event(line)` → vereinfachtes Ereignis (`text`, `tool` mit Name und Pfad, `result` mit Sitzung, Dauer, Kosten, `permission_denials`), unbekannte Zeilen werden übersprungen.
- Ersatz-Skript `tests/fake_claude.py`: liest die Standardeingabe, gibt je nach Umgebungsvariable feste JSON- oder Stream-Ereignisse aus, kann einen Fehler oder ein Hängen nachstellen (Hängen = wartet auf die Standardeingabe eines zweiten Kanals, kein `sleep`).
- [ ] **Tests:** `test_find_claude_order`, `test_find_claude_settings_first`, `test_prompt_via_stdin_not_argv`, `test_env_without_token`, `test_parse_event_kinds`, `test_parse_event_ignores_garbage`, `test_run_json_timeout_kills_group`.
- [ ] Commit `"Claude Code finden und aufrufen (Baustein für Einträge und Hintergrund)"`

### Task 2: Eintrag einarbeiten im Kern
**Dateien:** Neu `thebrain/entry.py`; `thebrain/claude_api.py` (allgemeiner Aufruf mit Schema), `thebrain/vaultwrite.py`, `thebrain/api.py`, `thebrain/server.py`; Tests `tests/test_entry.py`, `tests/test_claude_api.py`
- `rules_for(root, rel)` nach V5. `build_request(note_text, entry, rules)` → Auftrag mit Zeilennummern und Schema (V6).
- `apply_inserts(text_bytes, inserts)` → neuer Text; prüft V6 (Zeilen, Kopf, Anzahl, Länge); Zeilenenden und BOM bleiben.
- `propose(home, vault, rel, entry, with_time, engine, clock)` → `{id, diff, hinweis, expected}`; Vorschlag 30 min im Speicher (V10, Uhr als Parameter).
- `accept(home, vault, id, expected, clock)` → Einzelsicherung, `replace_file`; Konflikt bei geänderter Notiz.
- `append(home, vault, rel, entry, with_time, expected, clock)` (V4).
- `claude_api.ask_json(key, model, system, prompt, schema, urlopen)` für den API-Weg (V8).
- Schnittstellen: `POST /api/v/<id>/entry/propose`, `POST …/entry/accept`, `POST …/entry/append`, `POST …/entry/cancel`.
- [ ] **Tests:** `test_apply_inserts_keeps_old_lines`, `test_apply_inserts_bottom_up`, `test_apply_inserts_rejects_header_and_range`, `test_apply_inserts_keeps_crlf_bom`, `test_rules_nearest_files`, `test_propose_with_fake_claude`, `test_propose_bad_json_no_change`, `test_propose_api_engine`, `test_accept_backs_up_first`, `test_accept_conflict`, `test_accept_expired_with_fixed_clock`, `test_append_with_time_fixed_clock`.
- [ ] Commit `"Eintrag einarbeiten im Kern: nur Einfügungen, Vorschlag, Übernehmen"`

### Task 3: Eintrag einarbeiten in der Oberfläche
**Dateien:** `app.js`, `app.css`, `index.html`; Test `tests/test_web_assets.py`
- Knopf „Eintrag“ und ⌘⇧E (V3), Feld mit Schalter Uhrzeit (K6), Warteanzeige mit „Abbrechen“, Vorher/Nachher mit Übernehmen / Nochmal / Verwerfen (V9). Einstellungen → Claude Code: Pfad, Version, „Prüfen“, KI für Einträge (V1, V8).
- [ ] **Tests:** `test_web_has_entry_panel`. Oberfläche per Playwright prüfen (mit Ersatz-Skript als Claude Code).
- [ ] Commit `"Eintrag mit KI einarbeiten in der Oberfläche"`

### Task 4: Hintergrund-Lauf im Kern
**Dateien:** Neu `thebrain/runs.py`; `thebrain/prompt.py`, `thebrain/api.py`, `thebrain/server.py`; Tests `tests/test_runs.py`
- `PERMISSIONS` mit den drei Stufen als feste Argumentlisten (V12). `command(path, stufe, resume=None)`.
- `start(home, vault, folder, title, prompt, stufe, clock, before, resume=None)`: lehnt ab, wenn ein Lauf aktiv ist; Sicherung über `before` (V14); hängt den Hinweis aus V13 an; liest die Ereignisse in einem Faden, schreibt `laeufe/<id>.jsonl` (V19), hält eine Zusammenfassung im Speicher.
- `status(id, since)`, `cancel(id)`, `active()`, `list_runs(home)`, Höchstdauer (V17) über die Uhr, beim Ende des Kerns `stop_all()`.
- `plan_handoff` bekommt `mode: "terminal" | "background"` und `stufe`.
- Schnittstellen: `GET /api/runs`, `GET /api/runs/active`, `GET /api/runs/<id>?since=`, `POST /api/runs/<id>/cancel`, `POST /api/runs/<id>/reply` (V16), `POST /api/runs/<id>/terminal` (K7).
- [ ] **Tests:** `test_command_per_level_exact`, `test_never_skip_permissions`, `test_second_run_rejected`, `test_run_events_and_summary`, `test_run_denials_listed`, `test_cancel_kills_group`, `test_max_duration_with_fixed_clock`, `test_reply_uses_resume`, `test_handoff_background_backs_up_first`, `test_runs_keep_20`, `test_run_log_outside_vault_0600`.
- [ ] Commit `"Hintergrund-Lauf für Claude Code im Kern: Rechte-Stufen, Ereignisse, Abbrechen"`

### Task 5: Hintergrund-Lauf in Oberfläche und Hülle (mit K7, K8, K9)
**Dateien:** `planner.js`, `app.js`, `app.css`, `pages.js`, `mac/Sources/main.swift`; Tests `tests/test_web_assets.py`, `tests/test_mac_files.py`
- Übergabe-Fenster mit Wahl Terminal/Hintergrund und Rechte-Stufe (V11). Seite `#/lauf/<id>` (V15), Antwortfeld (V16), Hinweis in der Seitenleiste, Seite `#/laeufe` (K9), „Im Terminal fortsetzen“ (K7).
- Hülle: Nachfrage beim Beenden (V18) über `GET /api/runs/active`; Dock-Marke, Hüpfen und Mitteilung bei Ende (K8; Mitteilung über `UNUserNotificationCenter`, falls die unsignierte App sie nicht darf, bleiben Marke und Hüpfen). Menü „Gehe zu“ → Läufe.
- [ ] **Tests:** `test_web_has_run_page`, `test_swift_asks_before_quit_with_run`. Oberfläche per Playwright, Hülle im Mac-Job übersetzen.
- [ ] Commit `"Hintergrund-Lauf: Anzeige in der App, Antworten, Läufe, Nachfrage beim Beenden"`

### Task 6: Schlüsselbund und Paperless-Anbindung
**Dateien:** `thebrain/keychain.py`, neu `thebrain/paperless.py`, `thebrain/api.py`, `thebrain/server.py`, Oberfläche (Einstellungen); Tests `tests/test_keychain.py`, `tests/test_paperless.py`
- `keychain`: Dienst als Parameter (`SERVICES = {"claude": …, "paperless": …}`), bisheriger Eintrag bleibt gültig. Token-Format für Paperless prüfen (Hex/Buchstaben, 20–200 Zeichen).
- `paperless.py`: `check_url(url)` nach V21; `Client(url, token, fetch)` mit `info()`, `search(q, page)`, `document(id)`, `notes(id)`, `similar(id)`, `inbox_count()`, `preview(id)` (Datenstrom, Obergrenze), Namen von Korrespondenten, Typen und Tags 5 min zwischengespeichert. Fehlertexte ohne Token, gekürzt.
- Einstellungen → Paperless (V20), Anbindungen-Übersicht (V29).
- Schnittstellen: `GET/PUT /api/paperless/settings`, `PUT/DELETE /api/paperless/token`, `POST /api/paperless/check`.
- [ ] **Tests:** `test_keychain_two_services`, `test_check_url_http_only_private`, `test_token_never_in_response_or_error`, `test_client_headers`, `test_client_timeout_silent`, `test_names_cached_with_fixed_clock`, `test_paperless_off_by_default`.
- [ ] Commit `"Paperless-Anbindung: Einstellungen, Token im Schlüsselbund, Abruf im Kern"`

### Task 7: Paperless in der Suche und Seite Paperless (mit K3)
**Dateien:** `thebrain/api.py`, `thebrain/server.py`, `app.js`, `pages.js`; Tests `tests/test_api.py`
- `GET /api/paperless/search?q=&page=` (V23, V24), `GET /api/paperless/inbox`, Zahl für die Seitenleiste (K3).
- ⌘K: zweite Abfrage nach den Notiztreffern, eigene Gruppe, „Alle Treffer in Paperless“. Seite `#/paperless`.
- [ ] **Tests:** `test_paperless_search_mapped`, `test_paperless_search_short_query`, `test_search_notes_unaffected_when_unreachable`, `test_inbox_count`.
- [ ] Commit `"Paperless in der Suche und eigene Seite mit Posteingang"`

### Task 8: Paperless-Dokument anzeigen (mit K4, K5)
**Dateien:** `thebrain/paperless.py`, `thebrain/api.py`, `thebrain/server.py`, `thebrain/render.py` (Verweise), `app.js`, `pages.js`, `app.css`; Tests `tests/test_paperless.py`, `tests/test_render_inline.py`
- `GET /api/paperless/doc/<id>`, `GET /api/paperless/doc/<id>/preview` (PDF über den Kern), `POST /api/paperless/doc/<id>/open` (Zwischenspeicher, V25), `GET /api/paperless/doc/<id>/similar` (K4).
- Seite `#/paperless/<id>` (V25). Verweise auf Paperless in Notizen erkennen und in der App öffnen, „Verweis kopieren“ (K5).
- [ ] **Tests:** `test_doc_view_fields`, `test_preview_size_limit`, `test_open_cache_limit`, `test_similar`, `test_render_marks_paperless_link`, `test_copy_link_format`.
- [ ] Commit `"Paperless-Dokumente in der App anzeigen, ähnliche Dokumente, Verweise"`

### Task 9: Texterkennung für Scans und Bilder (mit K1)
**Dateien:** `mac/Sources/main.swift`, `thebrain/pdftext.py`, `thebrain/indexer.py`, `thebrain/config.py`, `thebrain/api.py`, `app.js`; Tests `tests/test_pdftext.py`, `mac/smoke.sh`
- Hülle: `--pdf-text <Datei> --ocr` und `--image-text <Datei>` (V26, K1).
- Kern: Texterkennung-Version im Zwischenspeicher (V28), Grenzen (V27), Schalter je Tresor `ocr = True`, Bilder als eigene Art in der Suche.
- [ ] **Tests:** mit Ersatz-Hilfsprogramm: `test_ocr_only_for_empty_pages`, `test_ocr_version_triggers_reread`, `test_ocr_limits`, `test_image_text_indexed`, `test_image_small_skipped`, `test_ocr_switch_off`. Mac-Job: `smoke.sh` erzeugt eine PDF nur mit Bild von Text und prüft, dass ein Wort erkannt wird.
- [ ] Commit `"Texterkennung für gescannte PDFs und Bilder mit Apple Vision"`

### Task 10: Aufgaben abhaken (K2)
**Dateien:** `thebrain/vaultwrite.py`, `thebrain/api.py`, `thebrain/server.py`, `app.js`, `pages.js`; Tests `tests/test_vaultwrite.py`, `tests/test_api.py`
- `vaultwrite.set_task_done(root, rel, line, text, expected)`: ändert in genau dieser Zeile `[ ]` zu `[x]`, nur wenn der Zeilentext noch passt; Rest byteweise gleich. Vorher Einzelsicherung.
- `POST /api/v/<id>/task/done`.
- [ ] **Tests:** `test_task_done_one_char`, `test_task_done_line_moved_conflict`, `test_task_done_backs_up_first`.
- [ ] Commit `"Aufgaben in der App abhaken"`

### Task 11: Hülle, Version, Anleitung
- [ ] Menüs: „Eintrag …“ ⌘⇧E (Ablage), „Paperless“ und „Läufe“ (Gehe zu).
- [ ] `__version__ = "0.6.0"`, README: Paperless einrichten (ohne Adresse), Texterkennung, Eintrag einarbeiten, Hintergrund-Lauf mit Rechte-Stufen, neue Schreibregeln, Kürzel.
- [ ] **Tests:** `test_version_is_0_6_0`. Übersetzen und Rauchtest im Mac-Job.
- [ ] Commit `"Hülle: neue Menüs; Version 0.6.0; Anleitung"`

---

## Nicht in Stufe 6
- Schreiben nach Paperless (Hochladen, Tags ändern): **bewusst nicht vorgesehen** (Entscheidung 30.11.2026, steht im Konzept: kein Senden an andere Dienste wie Paperless oder Immich).
- Lokale Kopie der Paperless-Texte für unterwegs.
- KI darf beim Einarbeiten umformulieren (Variante B) und „KI sucht selbst die passende Notiz“.
- Aufgaben wieder öffnen (`[x]` → `[ ]`).
- Widerspruchserkennung, Kommentare.
- Signieren der App bei Apple.

## Risiken
- **Mitteilungen bei unsignierter App:** `UNUserNotificationCenter` kann ohne Signatur verweigern. Dann bleiben Dock-Marke und Hüpfen (K8).
- **Modus `auto` in „Mit Befehlen“:** hängt von Version und Abo ab. Rückfall siehe V12, im Bericht festhalten.
- **Ausgabeformat von Claude Code** kann sich mit neuen Versionen ändern. Der Kern überspringt Unbekanntes, Task 1 prüft gegen die installierte Version.
- **Paperless 3.3:** Feldnamen der Such-Antwort vor dem Bau einmal am echten System prüfen (am Mac), Tests nutzen nachgebaute Antworten.

## Abnahme Stufe 6 (auf dem Mac)
1. `sh mac/build.sh install`, App zeigt Version 0.6.0.
2. Einstellungen → Claude Code: Pfad und Version werden erkannt.
3. Tagesnotiz öffnen, ⌘⇧E, Eintrag schreiben, „Mit KI einarbeiten“: Vorher/Nachher zeigt nur grüne neue Zeilen an passender Stelle. Übernehmen: Datei geändert, unter Sicherungen ein Einzelstand. „Unten anhängen“ mit Uhrzeit: Zeile `HH:MM – …` am Ende.
4. Notiz in einem anderen Programm ändern, während der Vorschlag offen ist, dann Übernehmen: Meldung „inzwischen geändert“, nichts geschrieben.
5. Planung → Übergabe „Im Hintergrund“, Stufe „Notizen bearbeiten“: Lauf erscheint in der App, Claudes Text läuft mit, geänderte Dateien am Ende, „Vorher/Nachher ansehen“ öffnet die Sicherung. Kein Terminal, keine Rückfrage.
6. Lauf mit einem Auftrag, der einen Befehl bräuchte (z. B. „führe ls aus“) in Stufe „Notizen bearbeiten“: Aktion erscheint unter „abgelehnt“.
7. Antwortfeld nutzen: neuer Lauf in derselben Sitzung. „Im Terminal fortsetzen“ öffnet das Terminal mit derselben Sitzung.
8. Während eines Laufs ⌘Q: Nachfrage; „Lauf abbrechen und beenden“ beendet auch Claude (`ps aux | grep claude` zeigt nichts mehr). Zweiten Lauf starten, während einer läuft: wird abgelehnt.
9. App in den Hintergrund, Lauf endet: Dock-Symbol hüpft, Marke, ggf. Mitteilung.
10. Einstellungen → Paperless: Adresse und Token eintragen, „Verbindung prüfen“ zeigt Version 3.3.0 und die Zahl der Dokumente. Im Schlüsselbund steht „The Brain 2.0 – Paperless“, in `~/Library/Application Support/The Brain 2.0/paperless.json` kein Token.
11. ⌘K mit einem Wort aus einem Paperless-Dokument: Gruppe „Paperless“ erscheint nach den Notizen. Klick öffnet das Dokument in der App mit Vorschau, Daten, ähnlichen Dokumenten. „Verweis kopieren“, in eine Notiz einsetzen (über Eintrag), Klick darauf öffnet das Dokument in der App.
12. WLAN aus: ⌘K findet Notizen sofort, Paperless-Gruppe zeigt „nicht erreichbar“, sonst keine Störung. Zahl am Paperless-Eintrag verschwindet.
13. Gescannte PDF ohne Textebene und einen Screenshot mit Text in den Tresor legen: nach einiger Zeit findet ⌘K Wörter daraus („Seite N · erkannt“ bzw. Bild-Zeichen).
14. Seite Aufgaben: Kästchen anklicken, Zeile in der Datei zeigt `- [x]`, sonst unverändert.
