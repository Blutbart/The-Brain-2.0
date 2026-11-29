# The Brain 2.0 – Stufe 2: Mac-Hülle, Leseansicht, Suche ⌘K – Umsetzungsplan

> **Für ausführende Agenten:** Pflicht-Skill: superpowers:executing-plans (oder superpowers:subagent-driven-development). Schritte nutzen Checkboxen (`- [ ]`).

**Stand:** Am 29.11.2026 abgestimmt. Alle Entscheidungen E1–E10 sind bestätigt (zweiter Nutzer: Mac mit M4, macOS 14 oder neuer).

**Ziel:** Eine Mac-App „The Brain 2.0“, die aus dem Dock startet, per globalem Kürzel die Suche öffnet und Notizen mit Tabellen, Bildern, Verweisen und Rückverweisen anzeigt. Dazu die Abnahme-Funde aus Stufe 1.

**Architektur:** Der Python-Kern aus Stufe 1 bekommt einen Markdown-Umwandler, eine Daten-Schicht für die Oberfläche (`api.py`) und einen kleinen Webserver nur auf 127.0.0.1. Die Oberfläche ist reines HTML/CSS/JS ohne Build-Schritt und liegt im Paket. Eine Swift-Hülle (eine Datei, ohne Xcode gebaut) startet den Kern mit dem mitgelieferten Python, zeigt die Oberfläche in einem WKWebView und liefert Dock-Symbol, globales Kürzel und Ordner-Dialog.

**Technik:** Python 3.11+ (im Paket: 3.13 aus *python-build-standalone*), nur Standardbibliothek. Swift mit `swiftc` aus den Command Line Tools, Frameworks AppKit, WebKit, Carbon (Kürzel), ServiceManagement. GitHub Actions für Tests, Mac-Build und Release.

**Grundlagen:** [Konzept](https://claude.ai/artifact/QtQXs5Nm6J9newZp6WyHnZ) (freigegeben 29.11.2026), Plan Stufe 1 (`docs/plans/2026-11-29-stufe-1-indexer.md`), Code auf `main` (Stand 1b2a272). Vorbild für die Hülle: `mac-app/` der Startseite („Zuhause“), gleiche Bauweise mit `build.sh`.

## Entscheidungen für Stufe 2 (bestätigt am 29.11.2026)

| Nr. | Frage | Entscheidung | Begründung |
|---|---|---|---|
| E1 | Prozessor und macOS | nur Apple-Chip (arm64), ab macOS 14 | ein Python im Paket statt zwei; Zuhause läuft schon so. Intel kostet doppeltes Python und `lipo`. |
| E2 | Globales Kürzel | ⌥⌘K: holt die App nach vorn und öffnet die Suche | ⌘K allein ist in anderen Apps belegt; ⌥⌘K merkt sich leicht. Später im Profil änderbar. |
| E3 | Markdown-Darstellung | eigener Umwandler in Python | keine Fremdteile, mit `unittest` in der Cloud prüfbar, Verweise lösen dieselben Regeln wie der Indexer auf. Alternative: fertige JS-Bibliothek (marked + DOMPurify), schneller gebaut, aber zwei Fremdteile ohne Tests. |
| E4 | Bilder aus dem Netz | nicht laden, stattdessen ein Link „Externes Bild öffnen“ | 100 % lokal, kein Nachladen beim Lesen. |
| E5 | Cluster | erste zwei Ordnerebenen; Cluster unter 3 Notizen gehen in den Oberordner; doppelte Namen bekommen den Oberordner dazu („privat / wiki“) | behebt doppelte Namen und Mini-Cluster; Werte je Tresor einstellbar. |
| E6 | Tresor-Einstellungen in der App | schon in Stufe 2: Ordner wählen, Ausschlüsse als Liste, Cluster-Werte, entfernen, neu einlesen | `vaults.json` von Hand war fehleranfällig; Nutzer sollen keine Datei bearbeiten. |
| E7 | Python im Paket | *python-build-standalone* (Astral), feste Version mit Prüfsumme, wird von `build.sh` geladen | fertiges, verschiebbares Python ohne Installation; Nutzer laden nur die fertige App. |
| E8 | Auslieferung | GitHub Actions baut bei einem Versions-Tag (`v0.2.0`) die ZIP-Datei und legt sie als Release ab | Die Nutzer laden die App, niemand braucht Werkzeuge. |
| E9 | Schlüsselbund | noch nicht in Stufe 2 | Stufe 2 braucht keinen Schlüssel; kommt mit dem Prompt-Generator (Stufe 4). |
| E10 | Neu einlesen | beim Start, per Knopf (⌘R) und wenn das Fenster nach vorn kommt, höchstens einmal pro Minute | Suche bleibt aktuell; die Leseansicht liest die Datei ohnehin frisch. |

## Globale Vorgaben

- Python nur Standardbibliothek. Oberfläche ohne Fremdbibliotheken, ohne Build-Schritt, ohne Netzzugriff (keine Schriften, Skripte oder Bilder von außen).
- Swift: eine Quelldatei `mac/Sources/main.swift`, gebaut mit `swiftc`, kein Xcode-Projekt, keine Swift-Pakete.
- Markdown bleibt die einzige Wahrheit. Die App ändert, verschiebt oder löscht nie eine Datei im Tresor. Einzige Schreibstelle bleibt `INDEX.md`, und nur wenn der Katalog für den Tresor eingeschaltet ist.
- Der Server lauscht nur auf `127.0.0.1`. Jeder Zugriff braucht das Start-Token der Hülle.
- Abgeleitete Daten und Einstellungen nur unter `app_home()`, nie im Tresor, nie in iCloud.
- Keine persönlichen Pfade, Namen oder Regeln im Code, in Tests oder im Paket. Bundle-Kennung `io.github.blutbart.thebrain`.
- Tests hängen nicht von Uhrzeit oder Datum ab. Zeitabhängige Logik bekommt eine Uhr als Parameter (`clock: Callable[[], float]`).
- Texte in der Oberfläche, Meldungen und Commits auf Deutsch.
- Testbefehl: `python3 -m unittest discover -s tests -v`

## Prüfschwerpunkte (Review Focus)

1. **Riesige oder kaputte Notizen** (Chat-Exporte mit mehreren MB, `"*" * 50000`, offene `[[`): kein Hängen, kein Absturz. → Test in Task 4 und 5.
2. **Port wechselt bei jedem Start:** Browser-Speicher (`localStorage`) geht dadurch verloren. Zustand (aktiver Tresor, zuletzt geöffnet) liegt deshalb serverseitig in `ui-state.json`. → Test in Task 7.
3. **Sonderzeichen in Namen:** Notiz `Ä b#c?.md` und Bild `Bild 1.png` in einem NFD-Ordner öffnen, verlinken und anzeigen sich korrekt. → Test in Task 6 und 7.
4. **Index veraltet:** Notiz nach dem Einlesen gelöscht oder umbenannt → klare Meldung „Notiz nicht mehr vorhanden, bitte neu einlesen“ statt Fehler. → Test in Task 6.
5. **Sicherheit:** Andere Programme oder Webseiten können über den lokalen Server nichts lesen (Token, Host-Prüfung, CSRF), kein Ausbruch aus dem Tresor über Dateipfade, und HTML/JS in Notizen wird nie ausgeführt (`<script>`, `onerror=`, `javascript:`). → Tests in Task 4, 5 und 7.

---

### Task 1: Titel säubern und Cluster neu bilden (Abnahme-Funde)

**Dateien:** Ändern: `thebrain/note.py`, `thebrain/graph.py`, `thebrain/config.py`, `thebrain/indexer.py`, `thebrain/catalog.py`; Tests: `tests/test_note.py`, `tests/test_graph.py`

**Schnittstellen:**
- Liefert:
  - `clean_title(s: str) -> str` in `note.py`: HTML-Zeichen auflösen (`html.unescape`, ein zweites Mal nur, wenn danach noch `&#\d+;` oder `&[a-z]+;` steht), Markdown entfernen (`**`, `__`, `` ` ``, `[[a|b]]` → `b`, `[[a]]` → `a`, `[t](u)` → `t`), Leerraum zusammenfassen, trimmen. Wird auf Titel aus Kopf und Überschrift angewandt, nicht auf Dateinamen.
  - `VaultConfig` neue Felder `cluster_depth: int = 2`, `cluster_min_size: int = 3`. Alte `vaults.json` ohne diese Felder lädt weiter.
  - `cluster_map(notes: list[Note], vault: VaultConfig) -> dict[str, str]` (id → Cluster-id), ersetzt `cluster_of`.
  - `cluster_labels(cluster_ids: Iterable[str], vault_name: str) -> dict[str, str]`

**Regeln Cluster (Modus `folder`):** Start = die ersten `cluster_depth` Teile des Ordnerpfads. Danach, tiefste zuerst und alphabetisch: Cluster (außer Wurzel `""`) mit weniger als `cluster_min_size` Notizen gehen in den Oberordner auf, so lange, bis keiner mehr zu klein ist. Bezeichnung = letzter Pfadteil; kommt eine Bezeichnung mehrfach vor, wird bei den Betroffenen so lange der nächsthöhere Ordner vorangestellt (Trenner ` / `), bis sie eindeutig ist. Wurzel = Tresor-Name. Modus `tag` bleibt wie bisher, ohne Zusammenlegen.

- [ ] **Schritt 1: Tests schreiben** – `test_title_html_entities` (`titel: "Plan&#32;A"` → `"Plan A"`, `# Fisch &amp; Chips` → `"Fisch & Chips"`, `# &amp;#32;Haus` → `"Haus"`), `test_title_strips_markdown` (`# **Haus** [[Garten|Beet]]` → `"Haus Beet"`), `test_title_c_sharp` (`# C#` → `"C#"`), `test_cluster_depth_two` (`a/b/c/n.md` → `"a/b"`), `test_small_cluster_merges_into_parent` (`a/x/1.md` allein, `a/y/` mit 3 Notizen → `a/x/1` liegt in `"a"`, `a/y/*` in `"a/y"`), `test_merge_climbs_to_root`, `test_duplicate_labels_get_parent` (`p/wiki`, `q/wiki` mit je 3 Notizen → `"p / wiki"`, `"q / wiki"`), `test_old_registry_without_cluster_fields_loads`, bestehender `test_graph_deterministic` bleibt grün.
- [ ] **Schritt 2: Tests laufen lassen** – FAIL.
- [ ] **Schritt 3: Umsetzen.** `build_graph`, `run_index` und `render_catalog` nutzen `cluster_map` und `cluster_labels`. `graph.json` behält `"version": 1` (nur Werte ändern sich).
- [ ] **Schritt 4: Gesamte Testsuite** – PASS.
- [ ] **Schritt 5: Commit** – `"Titel ohne HTML-Zeichen, Cluster nach Ordnertiefe mit Zusammenlegen"`

### Task 2: Tresor-Verwaltung: entfernen, ändern, sicher speichern

**Dateien:** Ändern: `thebrain/config.py`, `thebrain/__main__.py`; Tests: `tests/test_config.py`, `tests/test_indexer.py` (CLI)

**Schnittstellen:**
- Liefert:
  - `remove_vault(home: Path, vault_id: str) -> VaultConfig` – Eintrag entfernen, `home/vaults/<id>/` löschen (nur wenn der Pfad wirklich unter `home/vaults/` liegt). Der Tresor-Ordner und seine `INDEX.md` bleiben unberührt. Unbekannte id → `KeyError` mit deutscher Meldung.
  - `update_vault(home: Path, vault_id: str, *, name: str | None = None, exclude: list[str] | None = None, cluster_depth: int | None = None, cluster_min_size: int | None = None, catalog: bool | None = None) -> VaultConfig` – `catalog=False` setzt `catalog_path=None`, `True` setzt `"INDEX.md"`. Die id ändert sich bei Umbenennen nicht.
  - `validate_exclude(rules: list[str]) -> list[str]` – trimmen, Leere weg, Doppelte weg (Reihenfolge bleibt), Regeln mit `..` oder `\` → `ValueError`. `cluster_depth` 1–10, `cluster_min_size` 1–1000, sonst `ValueError`.
  - `add_vault(..., catalog: bool = True)` – neuer Parameter.
  - `_save_registry` schreibt atomar (temporäre Datei, `os.replace`).
  - CLI: `vault remove <id>` (Ausgabe: „Tresor entfernt. Der Ordner und eine vorhandene INDEX.md bleiben unverändert.“), `vault exclude <id> [--add REGEL] [--remove REGEL]` (zeigt danach die Liste).

- [ ] **Schritt 1: Tests schreiben** – `test_remove_vault_deletes_data_not_folder` (Tresor-Ordner mit SHA-256 vorher/nachher gleich, Datenordner weg), `test_remove_unknown_raises`, `test_update_exclude_validates` (`["/A/", " ", "/A/", "../x"]` → `ValueError`; ohne `../x` → `["/A/"]`), `test_update_catalog_off`, `test_save_atomic_no_tmp_left`, `test_cli_vault_remove_and_exclude` (über `subprocess`, Rückgabewerte 0/1).
- [ ] **Schritt 2: FAIL prüfen.** – **Schritt 3: Umsetzen.** – **Schritt 4: PASS prüfen.**
- [ ] **Schritt 5: Commit** – `"Tresor entfernen und Einstellungen ändern, vaults.json atomar speichern"`

### Task 3: Verweis-Index, Anhänge und Suchdatenbank erweitern

**Dateien:** Ändern: `thebrain/scan.py`, `thebrain/graph.py`, `thebrain/store.py`, `thebrain/indexer.py`, `thebrain/__main__.py`; Tests: `tests/test_scan.py`, `tests/test_graph.py`, `tests/test_store.py`

**Schnittstellen:**
- Liefert:
  - `ScanResult.assets: list[str]` – relative Pfade (NFC, sortiert) mit Endung aus `ASSET_EXT = (".png", ".jpg", ".jpeg", ".gif", ".webp", ".svg", ".heic", ".pdf")`, gleiche Ausschlussregeln wie Notizen, `disk_paths` gilt auch für sie.
  - `class LinkIndex(note_ids: Iterable[str], assets: Iterable[str] = ())` in `graph.py` mit `resolve_note(source_id: str, target: str) -> tuple[str | None, list[str]]` (gewählt, Kandidaten) und `resolve_asset(source_id: str, target: str) -> str | None`. Gleiche Regeln wie bisher (NFC + casefold, Pfad-Ende, nächster Ordner gewinnt, dann alphabetisch). Bei Anhängen zählt der Dateiname mit Endung; ein Ziel mit `/` wird zuerst relativ zur Notiz, dann ab Wurzel gesucht. `resolve_links` nutzt `LinkIndex` (Verhalten unverändert).
  - `build_store(db_path, notes, clusters, edges: Sequence[tuple[str, str]] = (), assets: Sequence[str] = ())` (bestehende Aufrufe bleiben gültig) – neue Tabellen `edges(source TEXT, target TEXT)`, `assets(path TEXT PRIMARY KEY)`, `meta(key TEXT PRIMARY KEY, value TEXT)` mit `schema=2`; `notes` bekommt Spalte `path`.
  - `load_link_index(db_path: Path) -> LinkIndex`, `backlinks(db_path: Path, note_id: str) -> list[dict]` (`{"id", "title"}`, nach Titel casefold), `note_meta(db_path: Path, note_id: str) -> dict | None` (`{"id", "path", "title", "cluster", "tags"}`), `list_notes(db_path: Path) -> list[dict]` (`{"id", "title"}`, nach id).
  - `search()` markiert Treffer im Ausschnitt mit `\x02` … `\x03` statt `[` … `]` (eckige Klammern im Text sind sonst nicht unterscheidbar). Die CLI wandelt für die Ausgabe in `[` `]` um.
  - Datenbank mit `schema` < 2 oder fehlend → Funktionen liefern leere Ergebnisse, die API meldet „bitte neu einlesen“.

- [ ] **Schritt 1: Tests schreiben** – `test_scan_collects_assets_with_exclude` (Bild in `.git/` fehlt, `Bild 1.png` in NFD-Ordner als NFC), `test_link_index_matches_resolve_links` (gleiche Kanten wie vorher auf dem Test-Tresor aus `test_indexer`), `test_resolve_asset_nearest_folder` (`a/bild.png`, `b/bild.png`, Quelle `b/n` → `b/bild.png`), `test_resolve_asset_relative_path`, `test_backlinks_sorted`, `test_snippet_markers_control_chars` (Text `[[x]] Haus` → Ausschnitt enthält `\x02Haus\x03` und unveränderte `[[x]]`), `test_old_schema_returns_empty`.
- [ ] **Schritt 2: FAIL prüfen.** – **Schritt 3: Umsetzen.** – **Schritt 4: PASS prüfen** (gesamte Suite).
- [ ] **Schritt 5: Commit** – `"Verweis-Index, Anhänge und Rückverweise in der Suchdatenbank"`

### Task 4: Markdown-Umwandler, Blöcke

**Dateien:** Neu: `thebrain/render.py`, `tests/test_render_blocks.py`

**Schnittstellen:**
- Verbraucht: `LinkIndex` (Task 3).
- Liefert:
  - `@dataclass RenderContext(source_id: str, links: LinkIndex, file_base: str, allow_remote_images: bool = False)` – `file_base` z. B. `"/api/v/<vault>/file/"`.
  - `@dataclass RenderResult(html: str, headings: list[tuple[int, str, str]], warnings: list[str])` – Überschriften als (Ebene, Text, Anker).
  - `render_markdown(body: str, ctx: RenderContext) -> RenderResult`
  - `heading_slug(text: str) -> str` – NFC, casefold, Leerraum → `-`, nur `\w` und `-`; Doppelte im selben Dokument bekommen `-2`, `-3`.

**Umfang Blöcke** (zeilenweise, ohne verschachtelte Regex-Rückverfolgung): ATX-Überschriften 1–6 (schließende `#` nur nach Leerzeichen, `# C#` bleibt), Setext (`===`, `---` unter Absatz), Absätze mit einfachem Zeilenumbruch als `<br>` (wie Obsidian), Code-Blöcke mit ``` und `~~~` (Sprache als `class="lang-x"`), eingerückter Code (4 Leerzeichen, nicht in Listen), Listen `-` `*` `+` `1.` `1)` verschachtelt, Aufgaben `- [ ]` / `- [x]` als deaktivierte Kästchen, Zitate `>` verschachtelt, Callouts `> [!typ] Titel` (mit `+`/`-` als `<details>`), Tabellen (GFM, Ausrichtung als `class="al-c"` usw., `\|` in Zellen, auch in `[[a\|b]]`), Trennlinie, Obsidian-Kommentare `%% … %%` werden ausgeblendet. Fußnoten, Formeln und Mermaid erscheinen als normaler Text bzw. Code. Keine `style`-Attribute (CSP).

- [ ] **Schritt 1: Tests schreiben** – `test_headings_and_slugs` (zwei gleiche Überschriften → `id="haus"`, `id="haus-2"`), `test_heading_c_sharp`, `test_paragraph_soft_break_br`, `test_fenced_code_escaped` (`<b>` im Code erscheint als `&lt;b&gt;`), `test_nested_lists_and_tasks`, `test_blockquote_and_callout` (`> [!warning] Achtung` → `<div class="callout callout-warning">` mit Titel), `test_table_alignment_and_escaped_pipe` (`| [[a\|b]] | x |` → eine Zelle mit Verweis-Text `b`), `test_setext_heading`, `test_obsidian_comment_hidden`, `test_pathological_input_terminates` (`"*" * 50000`, `"[" * 50000`, `"> " * 5000 + "x"`, 2 MB normaler Text – alle liefern ein Ergebnis; CI-Job hat `timeout-minutes: 10`).
- [ ] **Schritt 2: FAIL prüfen.** – **Schritt 3: Umsetzen** (Inline-Teil zunächst nur Text escapen, Task 5 ergänzt). – **Schritt 4: PASS prüfen.**
- [ ] **Schritt 5: Commit** – `"Markdown-Umwandler: Blöcke, Tabellen, Callouts"`

### Task 5: Markdown-Umwandler, Inline und Verweise

**Dateien:** Ändern: `thebrain/render.py`; Neu: `tests/test_render_inline.py`

**Umfang Inline:** Backslash-Escapes, Code-Spans, `**`/`__` fett, `*`/`_` kursiv (kein `_` innerhalb von Wörtern), `~~durch~~`, `==markiert==` → `<mark>`, Links `[t](url "titel")`, `<https://…>` und nackte `https://…`-Adressen, Bilder `![alt](pfad)`, Verweise `[[ziel]]`, `[[ziel|text]]`, `[[ziel#abschnitt]]`, `[[#abschnitt]]`, Einbettungen `![[datei]]`, `![[bild.png|300]]`, Tags `#tag` → `<span class="tag">`.

**Ausgabe (fest, die Oberfläche verlässt sich darauf):**
- Verweis gefunden: `<a class="wl" href="#/n/<urlcodierte id>[?a=<anker>]" data-note="<id>">text</a>`. Nicht gefunden: `<span class="wl broken" title="Notiz nicht gefunden">text</span>`.
- Markdown-Link auf `.md` (relativ) wird wie ein Verweis behandelt. `http`, `https`, `mailto` → `<a class="ext" href="…" rel="noopener">`. Alle anderen Schemata (`javascript:`, `data:`, `file:`) → nur Text.
- Bild/Einbettung eines Anhangs: `<img src="<file_base><urlcodierter pfad>" alt="…" loading="lazy">` (mit `width` bei `|300`); PDF → `<a class="file" href="…">Name.pdf</a>`; Anhang fehlt → `<span class="wl broken">`.
- `![[notiz]]` → `<a class="embed-note wl" href="#/n/…">↪ Titel</a>` (kein Einbetten des Inhalts in Stufe 2).
- Externes Bild bei `allow_remote_images=False` → `<a class="ext remote-img" href="…">Externes Bild öffnen: alt</a>`.
- Rohes HTML wird escaped, außer `<br>`, `<sub>`, `<sup>`, `<kbd>`, `<mark>`, `<u>`, `<details>`, `<summary>` ohne Attribute.

- [ ] **Schritt 1: Tests schreiben** – `test_emphasis_and_intraword_underscore` (`snake_case_name` bleibt), `test_code_span_not_parsed`, `test_wikilink_resolved_alias_anchor` (`[[Haus#Über Größe|hier]]` → `href="#/n/Haus?a=über-größe"`), `test_wikilink_broken`, `test_wikilink_umlaut_nfd` (NFD im Text, NFC-id), `test_relative_md_link_is_internal`, `test_image_embed_with_width`, `test_image_name_with_space_urlencoded` (`![[Bild 1.png]]` → `src=".../Bild%201.png"`), `test_remote_image_blocked`, `test_dangerous_html_escaped` (`<script>alert(1)</script>`, `<img src=x onerror=alert(1)>` erscheinen escaped), `test_javascript_link_not_linked`, `test_allowed_html_tags_kept` (`<br>`, `<kbd>`), `test_unclosed_brackets_terminate`.
- [ ] **Schritt 2: FAIL prüfen.** – **Schritt 3: Umsetzen.** – **Schritt 4: PASS prüfen.**
- [ ] **Schritt 5: Commit** – `"Markdown-Umwandler: Inline, Verweise, Bilder, sicheres HTML"`

### Task 6: Daten-Schicht für die Oberfläche

**Dateien:** Neu: `thebrain/api.py`, `thebrain/state.py`, `tests/test_api.py`

**Schnittstellen:**
- Verbraucht: Task 1–5, `run_index`.
- Liefert (alles ohne HTTP, gibt `dict`/`list` zurück):
  - `class ApiError(Exception)` mit `status: int`, `message: str` (deutsch).
  - `list_vaults(home) -> list[dict]` – `{"id", "name", "path", "exclude", "cluster_depth", "cluster_min_size", "catalog", "indexed": bool, "report": dict | None}`; `report` = letzter Bericht aus `vault_data_dir/report.json`.
  - `add_vault(home, path, name=None, catalog=True) -> dict` (bindet ein und liest sofort ein), `update_vault(home, vault_id, changes: dict) -> dict` (nur bekannte Schlüssel), `remove_vault(home, vault_id) -> None`.
  - `reindex(home, vault_id, *, clock=time.monotonic, min_interval=30.0, force=False) -> dict` – ein Lauf je Tresor gleichzeitig (Sperre); liegt der letzte Lauf kürzer als `min_interval` zurück und `force` ist falsch → `{"skipped": True, ...}`. Schreibt `report.json` (ohne Zeitangaben außer Dauer).
  - `tree_view(home, vault_id) -> dict` – `{"name", "path", "folders": [...], "notes": [{"id", "title"}]}` verschachtelt, sortiert nach casefold.
  - `note_view(home, vault_id, note_id) -> dict` – liest die Datei frisch vom Datenträger, parst und rendert: `{"id", "title", "path", "folder", "tags", "properties": [[schlüssel, text]], "html", "headings", "backlinks", "warnings"}`. Datei fehlt → `ApiError(404, "Notiz nicht mehr vorhanden, bitte neu einlesen.")`.
  - `search_view(home, vault_id, q, limit=20) -> list[dict]` – `{"id", "title", "folder", "snippet_html"}`; Ausschnitt erst escapen, dann `\x02`/`\x03` → `<mark>`/`</mark>`.
  - `home_view(home, vault_id) -> dict` – Zahlen aus `graph.json` und je Cluster die 8 meistverlinkten Notizen (`{"id", "label", "count", "top": [{"id", "title", "in"}]}`).
  - `resolve_file(home, vault_id, rel_path) -> tuple[Path, str]` – (Datei, Content-Type). Nur Pfade aus der Tabelle `assets`; NFC; kein absoluter Pfad, kein `..`; echter Pfad (`os.path.realpath`) muss im Tresor liegen; Symlinks abgelehnt. Sonst `ApiError(404)`.
  - `state.py`: `load_state(home) -> dict`, `save_state(home, data: dict) -> dict` in `app_home/ui-state.json`, atomar; erlaubte Schlüssel `active_vault: str`, `recent: dict[str, list[str]]` (je Tresor höchstens 20 ids); Unbekanntes wird verworfen.

- [ ] **Schritt 1: Tests schreiben** – `test_note_view_renders_and_backlinks`, `test_note_view_missing_file_404` (nach Einlesen Datei löschen), `test_note_view_umlaut_hash_question_mark` (Notiz `Ä b#c?.md` im NFD-Ordner), `test_tree_view_sorted_nested`, `test_search_view_escapes_then_marks` (Notiztext `<b>Haus</b>` → `&lt;b&gt;<mark>Haus</mark>&lt;/b&gt;`), `test_resolve_file_rejects_traversal_and_symlink` (`../x.png`, `/etc/hosts`, Symlink auf Datei außerhalb), `test_reindex_throttle_with_fake_clock` (Uhr als Liste von Werten, kein `sleep`), `test_state_roundtrip_and_limits` (25 recent → 20 bleiben, unbekannter Schlüssel verworfen), `test_add_vault_without_catalog_writes_nothing` (Tresor danach byte-gleich).
- [ ] **Schritt 2: FAIL prüfen.** – **Schritt 3: Umsetzen.** – **Schritt 4: PASS prüfen.**
- [ ] **Schritt 5: Commit** – `"Daten-Schicht für Leseansicht, Baum, Suche und Zustand"`

### Task 7: Lokaler Webserver

**Dateien:** Neu: `thebrain/server.py`, `tests/test_server.py`; Ändern: `thebrain/__main__.py`

**Schnittstellen:**
- Verbraucht: `api.py`, `state.py` (Task 6).
- Liefert:
  - `make_server(home: Path, token: str, port: int = 0) -> ThreadingHTTPServer` (bindet `127.0.0.1`).
  - `serve(home: Path, port: int = 0, token: str | None = None, open_browser: bool = False) -> int` – schreibt als erste Zeile auf stdout `THEBRAIN_READY port=<n>` (sofort `flush`), liest beim Start im Hintergrund alle Tresore ein, beendet sich sauber bei SIGTERM. Token fehlt → `secrets.token_urlsafe(32)` und die Adresse mit Token wird zusätzlich ausgegeben (Entwicklung im Browser).
  - Token-Quelle der Hülle: Umgebungsvariable `THEBRAIN_TOKEN`.
  - CLI: `python3 -m thebrain serve [--port N] [--open]`.
  - Protokoll nach `app_home/logs/core.log` (beim Start auf 1 MB gekürzt), ohne Notizinhalte.

**Routen:**

| Methode | Pfad | Zweck |
|---|---|---|
| GET | `/?t=<token>` | setzt Cookie `tb` (HttpOnly, SameSite=Strict), leitet auf `/` um |
| GET | `/`, `/static/<datei>` | Oberfläche aus `thebrain/web/` |
| GET/PUT | `/api/state` | Zustand lesen/schreiben |
| GET/POST | `/api/vaults` | Liste / einbinden `{path, name, catalog}` |
| PATCH/DELETE | `/api/v/<id>` | Einstellungen ändern / Tresor entfernen |
| POST | `/api/v/<id>/index` | neu einlesen (`?force=1`) |
| GET | `/api/v/<id>/home`, `/tree`, `/search?q=`, `/note?id=` | Daten aus Task 6 |
| GET | `/api/v/<id>/file/<pfad>` | Anhang ausliefern |

**Schutz:** `Host` muss `127.0.0.1:<port>` oder `localhost:<port>` sein, sonst 403. Ohne gültiges Cookie 401 mit Hinweis „Bitte über die App öffnen“ (Vergleich mit `hmac.compare_digest`). Schreibende Methoden brauchen zusätzlich den Kopf `X-TheBrain: 1`. Alle Antworten: `Content-Security-Policy: default-src 'self'; img-src 'self' data:; style-src 'self'; script-src 'self'; frame-ancestors 'none'`, `X-Content-Type-Options: nosniff`, API zusätzlich `Cache-Control: no-store`. `ApiError` → JSON `{"error": message}` mit passendem Status; andere Fehler → 500 mit allgemeiner Meldung, Einzelheiten nur im Protokoll.

- [ ] **Schritt 1: Tests schreiben** (Server im Thread mit Port 0, Zugriff mit `urllib`) – `test_requires_token_cookie`, `test_token_query_sets_cookie_and_redirects`, `test_rejects_foreign_host`, `test_write_needs_header`, `test_csp_and_nosniff_headers`, `test_note_and_search_endpoints`, `test_file_endpoint_traversal_blocked` (auch `%2e%2e%2f`), `test_static_index_served`, `test_state_survives_new_server` (Zustand schreiben, Server beenden, neuer Server auf anderem Port liest ihn), `test_ready_line_subprocess` (`python3 -m thebrain serve --port 0` mit `THEBRAIN_TOKEN`, erste Zeile lesen, Prozess beenden, Rückgabewert prüfen).
- [ ] **Schritt 2: FAIL prüfen.** – **Schritt 3: Umsetzen.** – **Schritt 4: PASS prüfen.**
- [ ] **Schritt 5: Commit** – `"Lokaler Webserver mit Token, Host-Prüfung und API"`

### Task 8: Oberfläche (Leseansicht, Baum, Suche, Einrichtung)

**Dateien:** Neu: `thebrain/web/index.html`, `thebrain/web/app.css`, `thebrain/web/app.js`, `tests/test_web_assets.py`

**Schnittstellen:**
- Verbraucht: Routen aus Task 7, HTML-Ausgabe aus Task 4/5 (Klassen `wl`, `broken`, `ext`, `tag`, `callout-*`, `embed-note`, `remote-img`, `al-*`).
- Liefert für die Hülle: `window.TheBrain.openSearch()`, `window.TheBrain.folderPicked(path: string)`, `window.TheBrain.reindex()`, `window.TheBrain.windowFocused()`. Erkennung der Hülle über `window.webkit?.messageHandlers?.thebrain`; Nachrichten an die Hülle: `{cmd: "pickFolder"}`.

**Aufbau:**
- Links Seitenleiste: Tresor-Auswahl, Ordnerbaum (aufklappbar, Zustand je Sitzung), unten „Einstellungen“. Mitte: Kopfzeile mit Zurück/Vor, Pfad als Brotkrumen, Suchfeld-Knopf „Suchen ⌘K“; darunter die Leseansicht: Titel, Tags, Eigenschaften (eingeklappt), Inhalt (max. 72 Zeichen breit), unten Rückverweise. Rechts Gliederung aus den Überschriften, nur bei breitem Fenster.
- Startansicht `#/`: Zahlen, Cluster-Karten mit den meistverlinkten Notizen, „Zuletzt geöffnet“.
- Suche: Überlagerung mit Eingabefeld, Treffer beim Tippen (80 ms Verzögerung), ↑/↓, Enter öffnet, Esc schließt; leere Eingabe zeigt „Zuletzt geöffnet“. Treffer: Titel, Ordner, Ausschnitt mit `<mark>`.
- Navigation per Hash: `#/`, `#/n/<id>?a=<anker>`, `#/einstellungen`, `#/einrichtung`. Anker scrollt zur Überschrift.
- Erster Start ohne Tresor → Einrichtung: „Ordner wählen …“ (Hülle) oder Pfadfeld (Browser), Name, Kästchen „Katalog INDEX.md im Tresor anlegen“ (an, mit Erklärung), Knopf „Einbinden und einlesen“ mit Fortschritt.
- Einstellungen je Tresor: Name, Pfad (nur lesen), Ausschlüsse als Liste mit Hinzufügen/Entfernen und kurzer Erklärung der drei Regelarten, Cluster-Tiefe und Mindestgröße, Katalog an/aus, „Neu einlesen“, letzter Bericht (Zahlen, Warnungen aufklappbar), „Tresor entfernen“ mit Bestätigung im Fenster (kein `confirm()`).
- Neu einlesen bei `windowFocused()` und `visibilitychange`, höchstens einmal pro 60 s (Server sperrt zusätzlich, Task 6).
- Optik: Systemschrift (`-apple-system`, `ui-monospace`), helles und dunkles Erscheinungsbild nach Systemeinstellung, Farben als CSS-Variablen, Tabellen mit waagerechtem Scrollen, Bilder max. volle Breite, Klick auf Bild vergrößert, Callouts farbig je Typ. Kein Inline-Stil, kein Inline-Skript (CSP).

- [ ] **Schritt 1: Tests schreiben** – `test_index_references_existing_files`, `test_no_external_urls_in_web` (kein `http://`/`https://` in `web/`, außer in Kommentaren), `test_no_inline_script_or_style` (`<script>` nur mit `src`, kein `style=`).
- [ ] **Schritt 2: FAIL prüfen.** – **Schritt 3: Umsetzen** (Skill `frontend-design` für die Optik nutzen). – **Schritt 4: PASS prüfen.**
- [ ] **Schritt 5: Sichtprüfung** – `python3 -m thebrain serve --open` mit einem Test-Tresor aus `tests/helpers.py`; Screenshots hell/dunkel per Playwright (nur zur eigenen Kontrolle, kein Test).
- [ ] **Schritt 6: Commit** – `"Oberfläche: Leseansicht, Ordnerbaum, Suche, Einrichtung"`

### Task 9: Mac-Hülle und Bau mit eingebautem Python

**Dateien:** Neu: `mac/Sources/main.swift`, `mac/Info.plist`, `mac/build.sh`, `mac/icon.swift`, `mac/python.env`; Ändern: `thebrain/__init__.py` (`__version__ = "0.2.0"`)

**`mac/python.env`:** `PY_VERSION`, `PBS_TAG` (Release von python-build-standalone), `PBS_FILE` (`cpython-<ver>+<tag>-aarch64-apple-darwin-install_only_stripped.tar.gz`), `PBS_SHA256`. Werte beim Umsetzen auf die aktuelle 3.13-Version setzen.

**`mac/build.sh`** (`sh mac/build.sh [--zip] [install]`), baut nach `~/Library/Caches/thebrain-build/` (außerhalb iCloud):
1. Python-Archiv laden (zwischengespeichert), Prüfsumme mit `shasum -a 256` prüfen, sonst Abbruch.
2. Nach `The Brain 2.0.app/Contents/Resources/python/` entpacken, `test/`, `idlelib/`, `tkinter/`, `ensurepip/` entfernen.
3. `thebrain/` nach `python/lib/python3.13/site-packages/thebrain/` kopieren (ohne `__pycache__`).
4. `swiftc -O -target arm64-apple-macos14.0` mit `-framework AppKit -framework WebKit -framework Carbon -framework ServiceManagement`.
5. Symbol aus dem SF-Symbol `brain` per `icon.swift`, `sips`, `iconutil`. `Info.plist` mit Version aus `__version__`.
6. Signieren ad hoc: zuerst jede Mach-O-Datei unter `python/` einzeln, dann die App; `codesign --verify --deep --strict`.
7. `--zip` → `The Brain 2.0-<version>.zip` mit `ditto -c -k --keepParent`. `install` → nach `/Applications` (sonst `~/Applications`).

**`main.swift`:**
- Startet `Resources/python/bin/python3 -I -m thebrain serve --port 0` mit `THEBRAIN_TOKEN` (32 Zufallsbytes, hex), wartet höchstens 15 s auf `THEBRAIN_READY port=<n>`, lädt `http://127.0.0.1:<n>/?t=<token>`. Kern stirbt → Fehlerseite mit Protokollpfad und Knopf „Neu starten“. Beim Beenden Kern mit SIGTERM beenden, nach 3 s SIGKILL.
- Fenster mit WKWebView, Größe gemerkt, schließt ohne die App zu beenden; Klick aufs Dock-Symbol öffnet es wieder.
- Globales Kürzel ⌥⌘K über `RegisterEventHotKey` (keine Bedienungshilfen-Freigabe nötig) → App nach vorn, `TheBrain.openSearch()`. Kürzel belegt → einmaliger Hinweis, App läuft weiter.
- Fenster kommt nach vorn → `TheBrain.windowFocused()`.
- Script-Message-Handler `thebrain`: `pickFolder` → `NSOpenPanel` (nur Ordner) → `TheBrain.folderPicked(path)`.
- Links mit `http`/`https`/`mailto` öffnen im Standardbrowser; nur `127.0.0.1:<n>` bleibt im Fenster.
- Menüs: App (Über, Beim Anmelden starten [SMAppService], Beenden), Ablage (Tresor hinzufügen … → `#/einrichtung`, Neu einlesen ⌘R), Bearbeiten (Ausschneiden, Kopieren, Einsetzen, Alles auswählen), Darstellung (Größer ⌘+, Kleiner ⌘−, Originalgröße ⌘0), Gehe zu (Suchen ⌘K, Zurück ⌘[, Vor ⌘]), Fenster.

- [ ] **Schritt 1: Bauen in der CI vorbereiten** – Swift lässt sich in der Cloud nicht übersetzen; geprüft wird über den Mac-Job aus Task 10.
- [ ] **Schritt 2: Umsetzen.**
- [ ] **Schritt 3: Rauchtest im Mac-Job** – mitgeliefertes Python startet `-I -m thebrain serve --port 0` und meldet `THEBRAIN_READY`; `-I -m unittest discover -s tests` mit dem mitgelieferten Python läuft grün; `codesign --verify` ok.
- [ ] **Schritt 4: Commit** – `"Mac-Hülle mit eingebautem Python, Kürzel und Ordner-Dialog"`

### Task 10: CI, Release und Anleitung

**Dateien:** Ändern: `.github/workflows/tests.yml`, `README.md`, `.gitignore`; Neu: `.github/workflows/release.yml`

- [ ] **Schritt 1: `tests.yml`** – bestehende Matrix bleibt, `timeout-minutes: 10`. Neuer Job `mac-app` auf `macos-14` (Apple-Chip): `sh mac/build.sh --zip`, Rauchtest aus Task 9, ZIP als Build-Artefakt hochladen.
- [ ] **Schritt 2: `release.yml`** – bei Tag `v*`: gleicher Bau, Prüfung, dass Tag und `__version__` übereinstimmen, dann `gh release create <tag> <zip> --generate-notes` mit `GITHUB_TOKEN`.
- [ ] **Schritt 3: README** – Abschnitt „Installation“: ZIP aus „Releases“ laden, entpacken, nach „Programme“ ziehen; erster Start unter macOS 15 und neuer: Doppelklick, dann *Systemeinstellungen → Datenschutz & Sicherheit → Trotzdem öffnen* (der Rechtsklick-Weg aus dem Konzept funktioniert dort nicht mehr); unter macOS 14 Rechtsklick → Öffnen. Abschnitt „Selbst bauen“ (`sh mac/build.sh install`, braucht nur die Command Line Tools). Kommandozeile mit dem mitgelieferten Python. Kennung im Beispiel `ai-os` statt `ai_os` korrigieren. `.gitignore`: `*.zip`.
- [ ] **Schritt 4: Push, CI grün prüfen** (alle Jobs, auch `mac-app`).
- [ ] **Schritt 5: Commit** – `"Mac-Build in der CI, Release bei Versions-Tag, Anleitung"`

---

### Abnahme Stufe 2 (auf dem Mac)

1. `sh mac/build.sh install` läuft ohne Xcode durch. „The Brain 2.0“ liegt in „Programme“ und zeigt sein Symbol im Dock.
2. Erster Start ohne Tresor: Einrichtung erscheint, AI_OS über „Ordner wählen …“ einbinden. Einlesen läuft, die Startansicht zeigt Cluster ohne doppelte Namen und ohne Mini-Cluster.
3. In den Einstellungen `/90 Archiv/` als Ausschluss ergänzen, neu einlesen: die Zahlen ändern sich. `vaults.json` wurde nicht von Hand angefasst.
4. Aus einer anderen App ⌥⌘K drücken: Fenster kommt nach vorn mit Suche. Eine bekannte Notiz eintippen: Treffer in unter einer Sekunde, Enter öffnet sie.
5. Eine Notiz mit Tabelle und Bild (`![[…png]]`) wird korrekt angezeigt. Verweise sind anklickbar, Rückverweise stehen unten, ein Link ins Netz öffnet im Standardbrowser.
6. Titel zeigen keine HTML-Zeichen wie `&#32;` mehr.
7. Zurück und Vor mit ⌘[ und ⌘] funktionieren. Hell und dunkel sehen gut aus.
8. Einen kleinen Testordner einbinden und in den Einstellungen wieder entfernen: der Ordner ist unverändert. `python3 -m thebrain vault remove <id>` funktioniert ebenso.
9. App beenden: `pgrep -fl "thebrain serve"` zeigt nichts mehr.
10. Optional, später: Ein zweiter Nutzer lädt die ZIP aus „Releases“ und startet die App nach der Anleitung.
