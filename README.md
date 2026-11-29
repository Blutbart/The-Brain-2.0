# The Brain 2.0

Lokale Second-Brain-App für Markdown-Tresore auf dem Mac. Sie liest einen Ordner mit Notizen ein, zeigt sie mit Tabellen, Bildern, Verweisen und Rückverweisen an und findet sie über eine Stichwortsuche (⌥⌘K von überall, ⌘K im Fenster) – ohne Cloud, ohne KI und ohne Netz. Die Notizen bleiben gewöhnliche Markdown-Dateien; die App ändert, verschiebt und löscht sie nie.

Voraussetzung: Mac mit Apple-Chip (M1 oder neuer), macOS 14 oder neuer.

## Installation

1. Auf GitHub unter **Releases** die Datei `The Brain 2.0-<version>.zip` laden.
2. Doppelklick auf die ZIP-Datei, dann **The Brain 2.0** in den Ordner **Programme** ziehen.
3. Erster Start (die App ist nicht von Apple beglaubigt):
   - **macOS 15 und neuer:** Die App per Doppelklick öffnen, den Hinweis schließen. Dann *Systemeinstellungen → Datenschutz & Sicherheit* öffnen, nach unten scrollen und bei „The Brain 2.0“ auf **Trotzdem öffnen** klicken, danach mit dem Passwort bestätigen.
   - **macOS 14:** Rechtsklick auf die App → **Öffnen** → **Öffnen**.
4. Beim ersten Start „Ordner wählen …“ klicken (oder den Notizordner aus dem Finder aufs Fenster ziehen) und „Einbinden und einlesen“ drücken.

Danach öffnet die App normal per Doppelklick. Über das App-Menü lässt sie sich mit „Beim Anmelden starten“ automatisch starten.

## Bedienung

| Kürzel | Wirkung |
|---|---|
| ⌥⌘K | aus jeder App: The Brain nach vorn holen und suchen |
| ⌘K | Suche im Fenster |
| ⌘R | Tresor neu einlesen |
| ⌘[ / ⌘] | zurück / vor (auch die Seitentasten der Maus) |
| ⌘+ / ⌘− / ⌘0 | Schrift größer / kleiner / Originalgröße |

Beendet man die App von außen (Aktivitätsanzeige, `kill`, Abmelden), räumt sie wie bei ⌘Q auf; der Kern beendet sich auch dann, wenn die App abstürzt.

Die App liest den Tresor beim Start, per ⌘R und wenn das Fenster nach vorn kommt (höchstens einmal pro Minute) neu ein. Ausschlüsse, Bereiche des Überblicks und den Katalog stellst du unter **Einstellungen → Tresor** ein.

Weitere Ordner bindest du ein, indem du sie aus dem Finder aufs Fenster oder aufs Dock-Symbol ziehst. Es öffnet sich die Einrichtung mit fertigem Pfad; eingebunden wird erst, wenn du „Einbinden und einlesen“ drückst. Ein schon eingebundener Ordner wechselt nur zu diesem Tresor.

## Überblick

Die Startseite zeigt den Tresor in drei Ansichten, umschaltbar oben rechts. Die zuletzt gewählte Ansicht merkt sich die App.

- **Wolke** (Standard): jede Notiz ist ein leuchtender Punkt. In der Mitte steht der Tresor selbst als Wolke in der Leuchtfarbe mit feinem Ring (dort liegen die Notizen direkt im Tresor bzw. ohne Tag; ihre Größe richtet sich wie bei jedem Bereich nach der Zahl dieser Notizen). Die Bereiche umkreisen ihn als farbige Nebel. Die Lage berechnet der Kern fest; nach dem Neu-Einlesen steht jede Notiz an derselben Stelle. Große Punkte haben viele Rückverweise.
  - Maus über einem Punkt: Titel und Bereich. Maus über der Tresor-Wolke: Kennzahlen des Tresors.
  - Klick: Vorschau rechts mit Anfang der Notiz und Verweisen in beide Richtungen. Doppelklick oder „In Leseansicht öffnen“: Leseansicht; ⌘[ führt an dieselbe Stelle der Wolke zurück.
  - Mausrad zoomt um den Zeiger, Ziehen verschiebt, Doppelklick ins Leere zeigt wieder alles. Tasten: `+` / `-` / `0` zoomen, Esc schließt die Vorschau.
- **Schichten**: Zusammenfassung mit Wissensbereichen als Kugel-Säulen (Klick springt zum Bereich in der Wolke), häufigsten Tags, Pflege (Verweise ins Leere und Notizen ohne Rückverweis lassen sich aufklappen), Anweisungen für Claude (`CLAUDE.md`, `AGENTS.md`, `SKILL.md`, Vorlagen-Ordner), Anbindungen (ab Stufe 4) und Fundament.
- **Liste**: die Bereiche als Karten mit den meistverlinkten Notizen.

Unter **Einstellungen → Darstellung** (gilt für alle Tresore):

- Erscheinung System · Hell · Dunkel (auch unten in der Seitenleiste). Hell zeigt die Wolke auf hellem Grund ohne Sterne.
- Figur als Schmuck oben in der Seitenleiste und im Fundament der Schichten: Raumschiff, Gehirn, Reaper, Atomkern oder ein eigenes Bild (PNG oder SVG bis 2 MB, liegt in den App-Daten, nie im Tresor).
- Leuchtfarbe Orange oder Blau (auch die Farbe der Tresor-Wolke), Stil Nebel oder Sternbild, Bewegung an oder aus.
- Zahlen in der Wolke an oder aus (Standard aus): Anzahl der Notizen hinter den Bereichsnamen. Die Zahlen stehen ohnehin in der Seitenleiste neben den Ordnern.
- Ist macOS auf „Bewegung reduzieren“ gestellt oder das Fenster verdeckt, steht die Wolke still.

In den Tresor-Einstellungen lässt sich wählen, ob Bereiche nach **Ordnern** oder nach **Tags** gebildet werden. Anhänge wie PDF öffnen per Klick im Standardprogramm (Vorschau).

Einzige Datei, die die App in den Tresor schreibt, ist der Katalog `INDEX.md` – und nur, wenn er eingeschaltet ist. Eine vorhandene fremde `INDEX.md` wird nie überschrieben. Alles andere (Landkarte `graph.json`, Anordnung der Wolke `layout.json`, Suchdatenbank, Einstellungen, Protokoll) liegt unter `~/Library/Application Support/The Brain 2.0`.

## Selbst bauen

Nötig sind nur die Command Line Tools (`xcode-select --install`), kein Xcode.

```
sh mac/build.sh install
```

Das Skript lädt ein festes Python (python-build-standalone, Version und Prüfsumme in `mac/python.env`), baut die Hülle mit `swiftc`, signiert ad hoc und kopiert die App nach `/Applications`. Gebaut wird außerhalb von iCloud unter `~/Library/Caches/thebrain-build/`. Mit `--zip` entsteht zusätzlich die ZIP-Datei; `sh mac/smoke.sh` prüft die gebaute App.

Eine neue Version erscheint, wenn ein Tag wie `v0.3.0` gepusht wird, der zu `__version__` in `thebrain/__init__.py` passt. GitHub Actions baut dann die ZIP-Datei und legt sie unter Releases ab.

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
