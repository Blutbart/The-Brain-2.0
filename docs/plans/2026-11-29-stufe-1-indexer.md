# The Brain 2.0 – Stufe 1: Tresor-Verwaltung und Indexer – Umsetzungsplan

> **Für ausführende Agenten:** Pflicht-Skill: superpowers:executing-plans (oder superpowers:subagent-driven-development). Schritte nutzen Checkboxen (`- [ ]`).

**Ziel:** Ein Kommandozeilen-Kern in Python, der beliebige Tresore einbindet und bei jedem Lauf ohne KI `INDEX.md` (Katalog), `graph.json` (Landkarte) und eine Suchdatenbank erzeugt.

**Architektur:** Paket `thebrain/` mit getrennten Bausteinen: Konfiguration → Scanner → Notiz-Parser → Verknüpfung/Cluster/Landkarte → Katalog → Suchdatenbank → Gesamtlauf mit CLI. Auslesen (Scanner, Parser) ist strikt vom Anzeigen getrennt; Stufe 1 hat keine Oberfläche. Abgeleitete Daten liegen außerhalb des Tresors, nur der Katalog liegt im Tresor.

**Technik:** Python 3.11 oder neuer, nur Standardbibliothek (`sqlite3` mit FTS5, `json`, `unicodedata`, `argparse`, `unittest`). GitHub Actions für die Tests.

**Konzept:** [The Brain 2.0 – Konzept](https://claude.ai/artifact/QtQXs5Nm6J9newZp6WyHnZ), freigegeben am 29.11.2026. Repo: `github.com/Blutbart/The-Brain-2.0`.

## Globale Vorgaben

- Nur Python-Standardbibliothek, keine Zusatzpakete, kein Build-Schritt.
- Markdown ist die einzige Wahrheit. Der Indexer verändert, verschiebt oder löscht nie eine Datei im Tresor. Einzige Schreibstelle im Tresor: die Katalogdatei.
- Landkarte und Datenbank liegen unter `app_home()`, nie im Tresor und nie in iCloud.
- Jeder Lauf ist deterministisch: gleiche Dateien → byte-gleiche Ausgaben. Keine Zeitstempel, keine Zufallswerte in `graph.json` und `INDEX.md`.
- Tests hängen nicht von Uhrzeit oder Datum ab und laufen auf Linux und macOS.
- Keine Pfade, Namen, E-Mail-Adressen oder Regeln von Sven im Code oder in Tests (öffentliche App). Beispiele mit neutralen Namen.
- Meldungen an Nutzer auf Deutsch. Commit-Nachrichten auf Deutsch, kurz.
- Testbefehl: `python3 -m unittest discover -s tests -v`

## Prüfschwerpunkte (Review Focus)

1. **Umlaute in Dateinamen:** macOS liefert Dateinamen zerlegt (NFD), Verweise sind meist zusammengesetzt (NFC). `[[Über Größe]]` muss `Über Größe.md` finden, egal in welcher Form. → Test in Task 3 und Task 4.
2. **Gleicher Dateiname in mehreren Ordnern** (z. B. `index.md` in zwei Brains): Auflösung ist eindeutig und stabil, die Mehrdeutigkeit wird gemeldet. → Test in Task 4.
3. **Kaputte Dateien:** fehlerhafter Kopfbereich, kein UTF-8, leere Datei. Kein Absturz, Notiz wird mit Ersatz-Titel indexiert, Warnung im Bericht. → Test in Task 3.
4. **Fremde Datei am Katalogpfad:** Eine vorhandene `INDEX.md` ohne Erkennungszeile wird nie überschrieben. → Test in Task 5.
5. **iCloud-Platzhalter, Verknüpfungen (Symlinks), unlesbare Dateien:** werden übersprungen und gezählt, keine Endlosschleife. → Test in Task 2.

---

### Task 1: Projektgerüst und Konfiguration

**Dateien:**
- Neu: `thebrain/__init__.py`, `thebrain/config.py`, `tests/__init__.py`, `tests/helpers.py`, `tests/test_config.py`, `.github/workflows/tests.yml`, `.gitignore`, `README.md`

**Schnittstellen:**
- Liefert:
  - `app_home() -> Path`: Umgebungsvariable `THEBRAIN_HOME`, sonst unter macOS `~/Library/Application Support/The Brain 2.0`, sonst `~/.local/share/the-brain-2`.
  - `DEFAULT_EXCLUDE: tuple[str, ...] = (".git/", ".obsidian/", ".claude/", ".trash/", "node_modules/", ".thebrain/")`
  - `@dataclass VaultConfig(id: str, name: str, path: str, exclude: list[str], cluster_mode: str = "folder", catalog_path: str | None = "INDEX.md", catalog_top_n: int = 10, title_keys: list[str] = ["titel", "title"], tag_keys: list[str] = ["tags"])`
  - `slugify(name: str) -> str` (klein, Umlaute → ae/oe/ue/ss, sonst `[a-z0-9-]`)
  - `load_registry(home: Path) -> list[VaultConfig]` (Datei `home/vaults.json`, fehlt → leere Liste)
  - `add_vault(home: Path, path: Path, name: str | None = None) -> VaultConfig` (Name fehlt → Ordnername; `exclude` = Kopie von `DEFAULT_EXCLUDE`; Fehler `ValueError` bei nicht vorhandenem Ordner, doppeltem Pfad oder doppelter id)
  - `get_vault(home: Path, vault_id: str) -> VaultConfig` (`KeyError` mit deutscher Meldung)
  - `vault_data_dir(home: Path, vault_id: str) -> Path` = `home/vaults/<id>/`, wird angelegt
- `tests/helpers.py`: `make_vault(root: Path, files: dict[str, str | bytes]) -> Path` legt Dateien an (Unterordner automatisch).

- [ ] **Schritt 1: Tests schreiben** – `test_add_and_load_roundtrip` (add_vault, dann load_registry liefert gleiche Werte), `test_slugify_umlaute` (`slugify("Second Brain privat") == "second-brain-privat"`, `slugify("Größe Ü") == "groesse-ue"`), `test_add_vault_duplicate_path_raises`, `test_add_vault_missing_folder_raises`, `test_app_home_env_override`. Alle Tests nutzen `tempfile.TemporaryDirectory` und `THEBRAIN_HOME`.
- [ ] **Schritt 2: Tests laufen lassen** – erwartet: FAIL (Modul fehlt).
- [ ] **Schritt 3: `config.py` umsetzen.** `vaults.json` mit `json.dumps(..., indent=2, ensure_ascii=False, sort_keys=True)`.
- [ ] **Schritt 4: Tests laufen lassen** – erwartet: PASS.
- [ ] **Schritt 5: CI anlegen** – `tests.yml` mit Matrix `ubuntu-latest`, `macos-latest`, Python `3.11` und `3.13`, Befehl wie oben. `.gitignore` für `__pycache__/`, `.DS_Store`. `README.md`: drei Sätze Zweck, Testbefehl. (Lizenz entscheidet Sven, noch nicht anlegen.)
- [ ] **Schritt 6: Commit** – `git commit -m "Projektgerüst und Tresor-Konfiguration"`

### Task 2: Scanner

**Dateien:** Neu: `thebrain/scan.py`, `tests/test_scan.py`

**Schnittstellen:**
- Liefert: `@dataclass ScanResult(notes: list[str], skipped: list[tuple[str, str]])` – `notes` = relative Pfade im POSIX-Format, NFC-normalisiert, sortiert; `skipped` = (Pfad, Grund), sortiert.
- `scan_vault(root: Path, exclude: Sequence[str], extra_exclude_files: Sequence[str] = ()) -> ScanResult`

**Regeln für `exclude`:** Führender `/` → Ordnerpfad ab Tresor-Wurzel (`/Archiv/`, `/90 Archiv/`). Ohne führenden `/`, mit Endung `/` → Ordnername, der überall ausgeschlossen wird (`.git/`). Ohne `/` am Ende → Dateimuster für `fnmatch` auf den Dateinamen (`*.tmp.md`). `extra_exclude_files` = exakte relative Pfade (für die Katalogdatei).
Notizen = Dateien mit Endung `.md` (Groß-/Kleinschreibung egal). Gründe in `skipped`: `"icloud-platzhalter"` (Name endet auf `.icloud`), `"symlink"`, `"unlesbar"`. Ordner-Symlinks werden nicht verfolgt (`os.walk(followlinks=False)`). Ausgeschlossene Dateien erscheinen nicht in `skipped`.

- [ ] **Schritt 1: Tests schreiben** – `test_finds_md_sorted_and_nfc` (Datei mit NFD-Namen `Über.md` erscheint als NFC `"Über.md"`), `test_excludes_dirname_anywhere` (`a/.git/x.md` fehlt), `test_excludes_root_path` (`/Archiv/` schließt `Archiv/x.md` aus, nicht `b/Archiv/y.md`), `test_file_pattern` (`*.tmp.md`), `test_icloud_placeholder_skipped`, `test_symlink_not_followed` (Ordner-Symlink auf sich selbst → keine Schleife; mit `unittest.skipIf` wenn Symlinks nicht möglich), `test_extra_exclude_file`.
- [ ] **Schritt 2: Tests laufen lassen** – FAIL.
- [ ] **Schritt 3: `scan_vault` umsetzen.**
- [ ] **Schritt 4: Tests laufen lassen** – PASS.
- [ ] **Schritt 5: Commit** – `"Scanner mit Ausschlussregeln"`

### Task 3: Notiz-Parser

**Dateien:** Neu: `thebrain/note.py`, `tests/test_note.py`

**Schnittstellen:**
- Liefert:
  - `@dataclass LinkRef(target: str, alias: str | None)` – `target` ohne `#Abschnitt`, NFC, getrimmt.
  - `@dataclass Note(id: str, path: str, title: str, tags: list[str], links: list[LinkRef], embeds: list[str], size: int, words: int, frontmatter: dict, body: str, warnings: list[str])` – `id` = `path` ohne `.md`.
  - `parse_frontmatter(text: str) -> tuple[dict, str, list[str]]` – (Daten, Rest, Warnungen). Unterstützt: `key: wert`, Inline-Listen `[a, "b"]`, Block-Listen mit `- x`, Anführungszeichen. Alles andere bleibt als Text. Fehlendes schließendes `---` → kein Kopf, Warnung `"Kopfbereich nicht geschlossen"`.
  - `parse_note(path: str, raw: bytes, title_keys: Sequence[str], tag_keys: Sequence[str]) -> Note`

**Regeln:** Dekodieren UTF-8 (BOM entfernen), bei Fehler `errors="replace"` + Warnung `"kein UTF-8"`. Titel: erster vorhandener `title_keys`-Wert, sonst erste Zeile `# Überschrift`, sonst Dateiname ohne Endung. Tags: Kopf-Felder aus `tag_keys` (Liste oder Text mit Kommas) plus `#tag` im Text (nicht in Code-Blöcken oder Inline-Code, nicht Überschriften, Zeichen `[\w/-]`, beginnt nicht mit Ziffer); führendes `#` entfernt, Duplikate ohne Rücksicht auf Groß/klein entfernt, sortiert. Verweise: `[[ziel]]`, `[[ziel|text]]`, `[[ziel#abschnitt]]`, außerdem Markdown-Links `[t](rel/pfad.md)` (URL-dekodiert, relativ zur Notiz → als Pfad ab Wurzel ohne `.md`). `![[datei]]` → `embeds`, nicht `links`. Code-Blöcke werden für Links und Tags ignoriert. `words` = Anzahl Wörter im Text ohne Kopf.

- [ ] **Schritt 1: Tests schreiben** – `test_title_from_frontmatter_key` (`titel: Haus` → `"Haus"`), `test_title_fallback_heading_then_filename`, `test_tags_frontmatter_and_inline` (`tags: [rad, Sport]` + `#sport #pv` → `["pv", "rad", "sport"]` – Groß/klein: erste Schreibweise gewinnt, Sortierung casefold), `test_links_alias_heading_embed` (`[[a|b]] [[c#x]] ![[bild.png]]` → links a, c; embeds bild.png), `test_markdown_relative_link` (in `x/n.md`: `[t](../y/Ziel%20A.md)` → `"y/Ziel A"`), `test_ignores_code_blocks`, `test_nfc_link_target` (NFD-Text → NFC-Ziel), `test_broken_frontmatter_no_crash`, `test_non_utf8_no_crash` (`b"\xff\xfe# T"` → Warnung, Titel vorhanden), `test_empty_file` (Titel = Dateiname, 0 Wörter).
- [ ] **Schritt 2: Tests laufen lassen** – FAIL.
- [ ] **Schritt 3: Parser umsetzen.**
- [ ] **Schritt 4: Tests laufen lassen** – PASS.
- [ ] **Schritt 5: Commit** – `"Notiz-Parser für Kopf, Titel, Tags und Verweise"`

### Task 4: Verknüpfung, Cluster und Landkarte

**Dateien:** Neu: `thebrain/graph.py`, `tests/test_graph.py`

**Schnittstellen:**
- Verbraucht: `Note`, `LinkRef` (Task 3), `VaultConfig` (Task 1).
- Liefert:
  - `@dataclass Resolution(edges: list[tuple[str, str]], broken: list[tuple[str, str]], ambiguous: list[dict])` – alles sortiert, Kanten ohne Duplikate und ohne Selbstverweise.
  - `resolve_links(notes: list[Note]) -> Resolution`
  - `cluster_of(note: Note, mode: str) -> str`
  - `build_graph(vault: VaultConfig, notes: list[Note], res: Resolution) -> dict`
  - `dump_json(obj: dict) -> str` = `json.dumps(obj, ensure_ascii=False, sort_keys=True, indent=1) + "\n"`

**Auflösung:** Vergleich nach NFC und `casefold()`. Ziel mit `/` → passt auf das Ende einer `id` (`a/b` passt auf `x/a/b`). Ziel ohne `/` → passt auf den Dateinamen-Teil der `id`. Mehrere Treffer → der mit dem längsten gemeinsamen Ordner-Präfix zur Quelle, bei Gleichstand der alphabetisch erste; Eintrag in `ambiguous` = `{"source", "target", "chosen", "candidates"}`. Kein Treffer → `broken` = (Quelle, Ziel-Text).

**Cluster:** `mode == "folder"` → Ordnerpfad der Notiz (`"a/b"` für `a/b/n.md`, `""` für die Wurzel). `mode == "tag"` → erster Tag, ohne Tag `""`. Cluster-Bezeichnung = letzter Teil des Pfads, für `""` der Tresor-Name.

**`graph.json`-Aufbau** (keine Zeitangaben):
`{"version": 1, "vault": {"id", "name"}, "stats": {"notes", "edges", "broken", "ambiguous", "clusters"}, "clusters": [{"id", "label", "count"}], "nodes": [{"id", "title", "cluster", "size", "words", "tags", "in", "out"}], "edges": [[quelle, ziel]], "broken": [[quelle, text]], "ambiguous": [...]}` – Listen nach `id` sortiert.

- [ ] **Schritt 1: Tests schreiben** – `test_resolve_by_basename_case_insensitive`, `test_resolve_nfd_file_nfc_link` (Datei-id in NFC aus Scanner, Link NFD im Text → Kante), `test_resolve_path_suffix`, `test_ambiguous_prefers_same_folder` (`a/index`, `b/index`, Quelle `a/x` → `a/index`, Eintrag in `ambiguous`), `test_broken_link_recorded`, `test_no_self_edges_no_duplicates`, `test_cluster_folder_and_root_label`, `test_graph_deterministic` (zweimal bauen, `dump_json` byte-gleich, Reihenfolge der Eingabe vertauscht → gleiches Ergebnis).
- [ ] **Schritt 2: Tests laufen lassen** – FAIL.
- [ ] **Schritt 3: Umsetzen.**
- [ ] **Schritt 4: Tests laufen lassen** – PASS.
- [ ] **Schritt 5: Commit** – `"Verweis-Auflösung, Cluster und Landkarte"`

### Task 5: Katalog `INDEX.md`

**Dateien:** Neu: `thebrain/catalog.py`, `tests/test_catalog.py`

**Schnittstellen:**
- Verbraucht: Landkarten-`dict` aus `build_graph` (Task 4).
- Liefert:
  - `MARKER = "<!-- Automatisch erzeugt von The Brain 2.0. Nicht von Hand bearbeiten, wird bei jedem Lauf neu geschrieben. -->"`
  - `class CatalogConflict(Exception)`
  - `render_catalog(graph: dict, top_n: int) -> str`
  - `write_catalog(root: Path, rel_path: str, content: str) -> str` → `"geschrieben"` oder `"unveraendert"`

**Inhalt:** Zeile 1 `MARKER`, dann `# Katalog: <Tresor-Name>`, eine Zeile Zahlen (Notizen, Verweise, kaputte Verweise, Cluster), dann je Cluster (nach `id` sortiert) `## <label>` mit Zeile `` `<cluster-id>` · N Notizen `` und den `top_n` Notizen mit den meisten eingehenden Verweisen (Gleichstand: `id`), je Zeile `- [[<id>|<Titel>]] – <in> Verweise`. Ohne Datum.
**Schreiben:** Existiert die Datei und beginnt nicht mit `MARKER` → `CatalogConflict` mit deutscher Meldung (Pfad nennen). Gleicher Inhalt → nicht schreiben. Schreiben atomar (temporäre Datei im selben Ordner, dann `os.replace`).

- [ ] **Schritt 1: Tests schreiben** – `test_render_top_n_and_order`, `test_render_has_marker_first_line`, `test_write_new_then_unchanged` (zweiter Aufruf → `"unveraendert"`, Änderungszeit gleich), `test_refuses_foreign_file` (vorhandene `INDEX.md` mit `# Mein Index` → `CatalogConflict`, Inhalt unverändert).
- [ ] **Schritt 2: FAIL prüfen.** – **Schritt 3: Umsetzen.** – **Schritt 4: PASS prüfen.**
- [ ] **Schritt 5: Commit** – `"Katalog INDEX.md mit Schutz vor Überschreiben"`

### Task 6: Suchdatenbank

**Dateien:** Neu: `thebrain/store.py`, `tests/test_store.py`

**Schnittstellen:**
- Verbraucht: `Note` (Task 3), Cluster-Zuordnung `dict[str, str]` (id → Cluster).
- Liefert:
  - `build_store(db_path: Path, notes: list[Note], clusters: dict[str, str]) -> None` – baut in `db_path.with_suffix(".tmp")` neu und ersetzt dann per `os.replace`.
  - `search(db_path: Path, query: str, limit: int = 20) -> list[dict]` – Einträge `{"id", "title", "snippet"}`, beste zuerst.

**Schema:** Tabelle `notes(id TEXT PRIMARY KEY, title, cluster, tags, size, words)`, virtuelle Tabelle `notes_fts USING fts5(id UNINDEXED, title, tags, body, tokenize="unicode61 remove_diacritics 2")`. Ranking `bm25(notes_fts, 0, 5.0, 3.0, 1.0)`. Suchtext: Wörter einzeln in Anführungszeichen, jedes mit `*` als Präfixsuche; Sonderzeichen des Nutzers dürfen keinen SQL-Fehler auslösen (leere oder ungültige Eingabe → leere Liste).

- [ ] **Schritt 1: Tests schreiben** – `test_search_finds_by_title_ranked_first` (Treffer im Titel vor Treffer im Text), `test_search_umlaut_and_prefix` (`"Große"` findet `"große"`, `"über"` findet `"Über"`, `"gro"` findet `"Große"` als Präfix), `test_search_special_chars_no_error` (`'"(*'` → `[]`), `test_rebuild_replaces_old` (zweiter Bau ohne Notiz → nicht mehr gefunden). Am Anfang: `skipTest` mit klarer Meldung, falls FTS5 fehlt.
- [ ] **Schritt 2: FAIL prüfen.** – **Schritt 3: Umsetzen.** – **Schritt 4: PASS prüfen.**
- [ ] **Schritt 5: Commit** – `"Suchdatenbank mit SQLite-Volltextsuche"`

### Task 7: Gesamtlauf, CLI und Abnahmetest

**Dateien:** Neu: `thebrain/indexer.py`, `thebrain/__main__.py`, `tests/test_indexer.py`; ändern: `README.md`

**Schnittstellen:**
- Verbraucht: alles aus Task 1–6.
- Liefert:
  - `@dataclass IndexReport(notes: int, edges: int, broken: int, ambiguous: int, skipped: int, warnings: list[str], catalog: str, seconds: float)`
  - `run_index(home: Path, vault_id: str) -> IndexReport` – Ablauf: Konfiguration laden → `scan_vault` (Katalogpfad über `extra_exclude_files` ausgeschlossen) → `parse_note` je Datei (Lesefehler → in `skipped`, kein Abbruch) → `resolve_links` → `build_graph` → `graph.json` in `vault_data_dir` nur schreiben, wenn geändert (atomar) → `build_store` (`index.sqlite`) → Katalog, falls `catalog_path` gesetzt. `CatalogConflict` bricht nicht ab: `catalog = "Konflikt: <Meldung>"`.
  - CLI: `python3 -m thebrain vault add <pfad> [--name NAME]`, `python3 -m thebrain vault list`, `python3 -m thebrain index <id>`, `python3 -m thebrain search <id> <suchtext>`. Ausgabe deutsch, Rückgabewert 0 bei Erfolg, 1 bei Fehler, 2 bei Katalog-Konflikt.

- [ ] **Schritt 1: Tests schreiben** – `test_end_to_end_two_runs_identical` (Testtresor mit ~8 Notizen inkl. Umlaut-Datei, kaputtem Kopf, `.git/`-Ordner, gleichem Dateinamen in zwei Ordnern; zwei Läufe → `graph.json` und `INDEX.md` byte-gleich), `test_vault_files_untouched` (SHA-256 aller Dateien außer Katalog vor/nach dem Lauf gleich, keine neuen Dateien außer Katalog), `test_catalog_conflict_reported_not_fatal`, `test_cli_index_and_search` (über `subprocess` mit `THEBRAIN_HOME`, Rückgabewerte prüfen).
- [ ] **Schritt 2: FAIL prüfen.** – **Schritt 3: Umsetzen.** – **Schritt 4: PASS prüfen** (gesamte Testsuite).
- [ ] **Schritt 5: README ergänzen** – Befehle der CLI, Hinweis auf Ausschlussregeln in `vaults.json` (Beispiel `"/Archiv/"`).
- [ ] **Schritt 6: Commit** – `"Gesamtlauf und Kommandozeile für den Indexer"`

### Abnahme Stufe 1 (durch Sven, lokal auf dem Mac)

1. `python3 -m thebrain vault add "<Pfad zu AI_OS>" --name AI_OS`, in `vaults.json` `"/90 Archiv/"` zu `exclude` ergänzen.
2. `python3 -m thebrain index ai_os` – läuft in wenigen Sekunden, Bericht nennt Notizen, Verweise, kaputte Verweise.
3. Zweiter Lauf: Katalog „unveraendert“.
4. `INDEX.md` im Tresor ansehen: Cluster und wichtigste Notizen plausibel.
5. Einen zweiten, kleinen Testordner einbinden und indexieren.
