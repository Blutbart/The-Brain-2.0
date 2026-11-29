# The Brain 2.0

Lokale Second-Brain-App für Markdown-Tresore auf dem Mac. Sie liest einen Ordner mit Notizen ein, zeigt sie mit Tabellen, Bildern, Verweisen und Rückverweisen an und findet sie über eine Stichwortsuche (⌥⌘K von überall, ⌘K im Fenster) – ohne Cloud, ohne KI und ohne Netz. Die Notizen bleiben gewöhnliche Markdown-Dateien; die App ändert, verschiebt und löscht sie nie.

Voraussetzung: Mac mit Apple-Chip (M1 oder neuer), macOS 14 oder neuer.

## Installation

1. Auf GitHub unter **Releases** die Datei `The Brain 2.0-<version>.zip` laden.
2. Doppelklick auf die ZIP-Datei, dann **The Brain 2.0** in den Ordner **Programme** ziehen.
3. Erster Start (die App ist nicht von Apple beglaubigt):
   - **macOS 15 und neuer:** Die App per Doppelklick öffnen, den Hinweis schließen. Dann *Systemeinstellungen → Datenschutz & Sicherheit* öffnen, nach unten scrollen und bei „The Brain 2.0“ auf **Trotzdem öffnen** klicken, danach mit dem Passwort bestätigen.
   - **macOS 14:** Rechtsklick auf die App → **Öffnen** → **Öffnen**.
4. Beim ersten Start „Ordner wählen …“ klicken, den Notizordner auswählen und „Einbinden und einlesen“ drücken.

Danach öffnet die App normal per Doppelklick. Über das App-Menü lässt sie sich mit „Beim Anmelden starten“ automatisch starten.

## Bedienung

| Kürzel | Wirkung |
|---|---|
| ⌥⌘K | aus jeder App: The Brain nach vorn holen und suchen |
| ⌘K | Suche im Fenster |
| ⌘R | Tresor neu einlesen |
| ⌘[ / ⌘] | zurück / vor |
| ⌘+ / ⌘− / ⌘0 | Schrift größer / kleiner / Originalgröße |

Die App liest den Tresor beim Start, per ⌘R und wenn das Fenster nach vorn kommt (höchstens einmal pro Minute) neu ein. Ausschlüsse, Bereiche der Übersicht und den Katalog stellst du unter **Einstellungen** ein.

Einzige Datei, die die App in den Tresor schreibt, ist der Katalog `INDEX.md` – und nur, wenn er eingeschaltet ist. Eine vorhandene fremde `INDEX.md` wird nie überschrieben. Alles andere (Landkarte `graph.json`, Suchdatenbank, Einstellungen, Protokoll) liegt unter `~/Library/Application Support/The Brain 2.0`.

## Selbst bauen

Nötig sind nur die Command Line Tools (`xcode-select --install`), kein Xcode.

```
sh mac/build.sh install
```

Das Skript lädt ein festes Python (python-build-standalone, Version und Prüfsumme in `mac/python.env`), baut die Hülle mit `swiftc`, signiert ad hoc und kopiert die App nach `/Applications`. Gebaut wird außerhalb von iCloud unter `~/Library/Caches/thebrain-build/`. Mit `--zip` entsteht zusätzlich die ZIP-Datei; `sh mac/smoke.sh` prüft die gebaute App.

Eine neue Version erscheint, wenn ein Tag wie `v0.2.0` gepusht wird, der zu `__version__` in `thebrain/__init__.py` passt. GitHub Actions baut dann die ZIP-Datei und legt sie unter Releases ab.

## Kommandozeile

Der Kern läuft auch ohne Oberfläche. Mit dem Python aus der App:

```
PY="/Applications/The Brain 2.0.app/Contents/Resources/python/bin/python3"
"$PY" -I -m thebrain vault add <pfad> [--name NAME]          # Ordner als Tresor einbinden
"$PY" -I -m thebrain vault list                              # eingebundene Tresore zeigen
"$PY" -I -m thebrain vault exclude <id> --add "/Archiv/"     # Ausschluss ergänzen (--remove entfernt)
"$PY" -I -m thebrain vault remove <id>                       # Tresor austragen, Ordner bleibt unverändert
"$PY" -I -m thebrain index <id>                              # einlesen, Landkarte, Suche, Katalog erzeugen
"$PY" -I -m thebrain search <id> <suchtext>                  # im Tresor suchen
"$PY" -I -m thebrain serve --open                            # Oberfläche im Browser (zum Entwickeln)
```

Aus dem Quellordner geht es genauso mit `python3 -m thebrain …` (Python 3.11 oder neuer). Die Kennung (`<id>`) entsteht aus dem Namen: aus „AI OS“ wird `ai-os`.

Rückgabewerte: 0 = Erfolg, 1 = Fehler, 2 = Katalog-Konflikt.

## Ausschlussregeln

- `/Archiv/` – Ordner ab der Tresor-Wurzel
- `.git/` – Ordnername, überall ausgeschlossen
- `*.tmp.md` – Dateimuster auf den Dateinamen

Regeln mit `..` oder `\` werden abgelehnt.

## Entwicklung

Nur Python-Standardbibliothek, Oberfläche ohne Fremdbibliotheken und ohne Build-Schritt (`thebrain/web/`), Hülle in einer Swift-Datei (`mac/Sources/main.swift`).

Tests: `python3 -m unittest discover -s tests -v`
