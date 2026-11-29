# The Brain 2.0

Lokale Second-Brain-App für Markdown-Tresore. Stufe 1 ist ein Kommandozeilen-Kern in Python (nur Standardbibliothek), der Tresore einbindet und daraus Katalog, Landkarte und Suchdatenbank erzeugt – ohne KI und ohne Netz.

Tests: `python3 -m unittest discover -s tests -v`

## Benutzung

```
python3 -m thebrain vault add <pfad> [--name NAME]   # Ordner als Tresor einbinden
python3 -m thebrain vault list                       # eingebundene Tresore zeigen
python3 -m thebrain index <id>                       # einlesen, Landkarte, Suche, Katalog erzeugen
python3 -m thebrain search <id> <suchtext>           # im Tresor suchen
```

Rückgabewerte: 0 = Erfolg, 1 = Fehler, 2 = Katalog-Konflikt (eine fremde `INDEX.md` wird nie überschrieben).

Der Indexer verändert, verschiebt und löscht nie Dateien im Tresor. Einzige Schreibstelle im Tresor ist die Katalogdatei `INDEX.md`. Landkarte (`graph.json`) und Suchdatenbank (`index.sqlite`) liegen im Programmordner (`THEBRAIN_HOME`, sonst unter macOS `~/Library/Application Support/The Brain 2.0`).

## Ausschlussregeln

In `vaults.json` (im Programmordner) steht je Tresor die Liste `exclude`:

- `"/Archiv/"` – Ordner ab der Tresor-Wurzel
- `".git/"` – Ordnername, überall ausgeschlossen
- `"*.tmp.md"` – Dateimuster auf den Dateinamen
