# The Brain 2.0 – Stufe 3: Überblick als Wolke – Umsetzungsplan

> **Für ausführende Agenten:** Pflicht-Skill: superpowers:executing-plans (oder superpowers:subagent-driven-development). Schritte nutzen Checkboxen (`- [ ]`).

**Stand:** 29.11.2026, im Thread abgestimmt (Skizze Version 5), freigegeben.

**Ziel:** Die starre Text-Startseite wird zum Überblick mit drei Ansichten: **Schichten**, **Wolke** und **Liste**. Die Wolke zeigt jede Notiz als leuchtenden Punkt in farbigen Galaxie-Nebeln auf schwarzem Sternenhimmel, mit einer austauschbaren Figur in der Mitte. Klick auf einen Punkt öffnet die Vorschau, Doppelklick die Leseansicht. Dazu: Hell/Dunkel-Schalter in der App, Ordner aus dem Finder hineinziehen, die 8 aufgeschobenen Kleinpunkte aus Stufe 2.

**Architektur:** Der Python-Kern berechnet die Positionen der Punkte fest und gleich bei jedem Lauf (`layout.py`, Ergebnis `layout.json` neben `graph.json`). Die Oberfläche zeichnet nur, auf Canvas, ohne Bibliothek. Schmuck (Sterne, Nebel, Staub) erzeugt die Oberfläche mit einem Zufallsgenerator, dessen Startwert aus der Bereichs-Kennung kommt, also ebenfalls immer gleich. Die Figuren werden auf Canvas gerendert; ihr Code kommt aus der Skizze.

**Grundlagen:**
- [Konzept](https://claude.ai/artifact/QtQXs5Nm6J9newZp6WyHnZ) (freigegeben 29.11.2026)
- Plan Stufe 2 im Repo (`docs/plans/2026-11-29-stufe-2-huelle-lesen-suche.md`), Code auf `main` (Stand 1d4688f, v0.2.0)
- Bericht Stufe 2: `/mnt/project-files/the-brain-2/stufe-2-bericht.md`
- **Skizze (verbindlich für Optik und Bedienung):** [Wolken-Überblick Skizze](https://claude.ai/artifact/EAfXWeW5DehvBbdt3D5ibU), Datei `/mnt/project-files/the-brain-2/skizzen/wolke-skizze.html`. Wird in Task 0 nach `docs/skizzen/stufe-3-wolke.html` ins Repo kopiert.

## Entscheidungen für Stufe 3

Im Thread festgelegt (29.11.2026):

| Nr. | Frage | Entscheidung |
|---|---|---|
| E1 | Startseite | Der Überblick ersetzt die Text-Startseite. Oben ein Umschalter mit drei einzeln klickbaren Feldern **Schichten · Wolke · Liste**, das Fenster darunter schaltet um. Standard: Wolke. „Liste“ sind die bisherigen Bereichs-Karten. |
| E2 | Hintergrund | Schwarzer Sternenhimmel, Galaxie-Nebel wie der Vorlage, keine Strahlen. Feine Linien von der Mitte zu jedem Bereich. |
| E3 | Verweislinien | Nur für den gewählten Punkt. Das Bild soll ruhig wirken. |
| E4 | Hell/Dunkel | Eigener Schalter System · Hell · Dunkel. Die Wolke folgt ihm: im hellen Modus heller Grund ohne Sterne. |
| E5 | Figur in der Mitte | Austauschbar: **Raumschiff** (Standard), Gehirn, Reaper, Atomkern (bewegt), eigenes Bild. Alle selbst gerendert, ruhig bewegt (schweben, atmen, flackernde Triebwerke). |
| E6 | Statistik | Maus über der Figur zeigt ein kleines Popup mit Kennzahlen. Ein Klick auf die Figur macht nichts. Die Schichten öffnet man über den Umschalter oben. |
| E7 | Schichten | Zusammenfassung wie der Vorlage: Wissensbereiche als Kugel-Säulen, Tags, Pflege, Anweisungen, Anbindungen, Fundament mit Figur. Klick auf eine Säule springt in der Wolke zu diesem Bereich. |
| E8 | Einstellungen | Figur, Leuchtfarbe, Stil und Bewegung stehen unter Einstellungen → Darstellung und gelten für alle Tresore. Hell/Dunkel zusätzlich unten in der Seitenleiste. |
| E9 | Paperless | In den Anbindungen als Platzhalter zeigen, für Stufe 4 vorgemerkt („falls nötig“). |

Nachbesserung aus der Abnahme (29.11.2026, ersetzt E5 und E6 teilweise):

| Nr. | Frage | Entscheidung |
|---|---|---|
| E10 | Was steht in der Mitte? | Der **Tresor selbst** ist die große Wolke in der Mitte; dort liegen die Notizen direkt im Tresor (bzw. ohne Tag). Die Bereiche umkreisen ihn. Allgemein für jeden Tresor, nicht auf AI_OS zugeschnitten. Maus über der Tresor-Wolke zeigt die Kennzahlen. |
| E11 | Figur | Nur noch Schmuck außerhalb der Wolke: oben in der Seitenleiste und im Fundament der Schichten. Auswahl bleibt unter Einstellungen → Darstellung. |
| E12 | Zahlen in der Wolke | Schalter „Zahlen in der Wolke“ unter Einstellungen → Darstellung, Standard aus. Die Zahlen stehen schon in der Seitenleiste neben den Ordnern. |
| E13 | Maus-Seitentasten | Zurück- und Vor-Taste der Maus wirken wie ⌘[ und ⌘]. |
| E14 | Größe und Aussehen der Mitte (zweite Abnahme) | Die Tresor-Wolke wird wie jeder Bereich nach ihren eigenen Notizen bemessen (etwas größer, kleine Mindestgröße) und sieht aus wie die Bereiche (Nebel oder Sternbild), nur rund, in der Leuchtfarbe und mit feinem Ring. Sie überdeckt keinen Bereich. |
| E15 | Beenden | Wird die App von außen beendet, räumt sie auf wie bei ⌘Q (Rückgabewert 0, kein Neustart durch launchd). Der Kern beendet sich selbst, wenn die App weg ist. |

Meine Vorschläge (im Thread genannt, nicht widersprochen; bitte beim Lesen prüfen):

| Nr. | Frage | Vorschlag | Begründung |
|---|---|---|---|
| V1 | Wer berechnet die Positionen? | Der Python-Kern, fest und gleich bei jedem Lauf | Jede Notiz steht immer an derselben Stelle, man findet sich wieder. Mit `unittest` prüfbar. Alternative Kräfte-Simulation im Browser: lebendiger, springt aber bei jedem Öffnen und ist nicht testbar. |
| V2 | Anordnung | Bereiche im Ring um die Mitte, groß und klein abwechselnd; Nebel quer zum Ring gestreckt; in jedem Nebel die meistverlinkten Notizen innen (Sonnenblumen-Muster) | so wie in der Skizze |
| V3 | Bereiche | nach Ordnern (wie bisher) oder nach Tags, je Tresor in den Einstellungen wählbar. Nach Verlinkung erst später | `cluster_mode = "tag"` gibt es schon im Kern, fehlt nur in der Oberfläche |
| V4 | Ordner hineinziehen | Fenster und Dock-Symbol nehmen Ordner an. Es öffnet sich die Einrichtung mit fertigem Pfad und Namen, eingebunden wird erst per Klick. Ein schon eingebundener Ordner wechselt zu diesem Tresor. Eine Datei statt eines Ordners ergibt einen Hinweis. Bei mehreren Ordnern zählt der erste, mit Hinweis | Der Mensch entscheidet. |
| V5 | Eigenes Bild | PNG oder SVG bis 2 MB, liegt in `app_home()`, nie im Tresor. SVG wird nur als Bild gezeichnet (kein Skript möglich) | |
| V6 | Bewegung | Standard an. Schaltet die Systemeinstellung „Bewegung reduzieren“ an, ist sie aus. Ist das Fenster verdeckt oder minimiert, steht die Zeichnung still. Höchstens 30 Bilder pro Sekunde | Akku und Ruhe |
| V7 | PDF-Links | öffnen im Standardprogramm (Vorschau). Der Kern ruft dafür `open` mit dem geprüften Pfad auf | löst Kleinpunkt 8 ohne Umweg über die Hülle |
| V8 | „Anweisungen“ in den Schichten | zählt Notizen mit dem Dateinamen `CLAUDE.md`, `AGENTS.md`, `SKILL.md` und Notizen in Ordnern, deren Name „vorlage“ oder „template“ enthält | allgemein für Claude-Nutzer, nicht auf AI_OS zugeschnitten |
| V9 | Version | 0.3.0, Release wie bisher; den Tag pusht der Besitzer des Repos selbst | |

## Globale Vorgaben

- Python nur Standardbibliothek. Oberfläche ohne Fremdbibliotheken, ohne Build-Schritt, ohne Netzzugriff.
- Swift: weiter eine Quelldatei `mac/Sources/main.swift`, gebaut mit `swiftc`, kein Xcode.
- Markdown bleibt die einzige Wahrheit. Die App ändert, verschiebt oder löscht nie eine Datei im Tresor. Einzige Schreibstelle bleibt `INDEX.md`, wenn der Katalog an ist.
- Abgeleitete Daten und Einstellungen nur unter `app_home()`.
- Tests hängen nicht von Uhrzeit oder Datum ab. Zeitabhängiges bekommt eine Uhr als Parameter. Keine Zeitmessung als Testbedingung.
- Keine persönlichen Pfade, Namen oder Regeln im Code, in Tests oder im Paket.
- Texte in Oberfläche, Meldungen und Commits auf Deutsch.
- Testbefehl: `python3 -m unittest discover -s tests -v`

## Prüfschwerpunkte

1. **Gleiches Bild bei jedem Lauf:** Notizen in anderer Reihenfolge eingelesen → identische `layout.json`. → Task 3.
2. **Große Tresore:** 10.000 Notizen in 40 Bereichen: Layout ohne quadratische Laufzeit, Oberfläche zeichnet nur Sichtbares, Staub ist pro Bereich gedeckelt. → Task 3 und 6.
3. **Leere und kleine Tresore:** 0 Notizen, 1 Notiz, nur Wurzel-Bereich. Kein Absturz, freundliche Meldung. → Task 3, 4, 6.
4. **Sicherheit:** Hochgeladenes Bild prüfen (Größe, Art), `open` nur für Pfade aus der Anhang-Tabelle, Titel in Canvas und Popups nie als HTML einsetzen. → Task 5 und 6.
5. **Akku:** Bewegung aus oder Fenster verdeckt → keine Dauer-Zeichnung. → Task 6 (Sichtprüfung) und Task 9.

---

### Task 0: Plan und Skizze ins Repo

- [ ] Diesen Plan nach `docs/plans/2026-11-29-stufe-3-ueberblick.md` und die Skizze nach `docs/skizzen/stufe-3-wolke.html` kopieren.
- [ ] Commit: `"Plan und Skizze für Stufe 3"`

### Task 1: Kleinpunkte aus Stufe 2 (Markdown, Server, Zustand)

**Dateien:** `thebrain/render.py`, `thebrain/server.py`, `thebrain/api.py`, `thebrain/state.py`, `thebrain/web/app.js`; Tests: `tests/test_render_inline.py`, `tests/test_render_blocks.py`, `tests/test_server.py`, `tests/test_api.py`

- Überschriften-Anker bekommen das Präfix `h-` (`id="h-haus"`). Verweise `#/n/<id>?a=haus` bleiben gültig, die Oberfläche sucht `h-` + Anker. Damit überdeckt keine Überschrift mehr Elemente der Oberfläche.
- Link-Ziele dürfen ausgeglichene runde Klammern enthalten (`[x](https://de.wikipedia.org/wiki/A_(B))`).
- Erlaubte HTML-Tags, die im selben Block nicht geschlossen werden (`<details>` ohne `</details>`), werden escaped statt durchgereicht.
- Cookie-Name enthält den Port: `tb_<port>`.
- `search_view` ohne Index → `ApiError(409, REINDEX_HINT)`; die Suche zeigt den Hinweis mit Knopf „Neu einlesen“.
- `ui-state.json`: `recent` nur für vorhandene Tresore, höchstens 50 Tresor-Einträge; Unbekanntes wird verworfen.

- [ ] **Tests:** `test_heading_ids_have_prefix`, `test_anchor_link_matches_prefixed_id`, `test_url_with_balanced_parens`, `test_url_unbalanced_paren_stops`, `test_unclosed_details_escaped`, `test_closed_details_kept`, `test_cookie_name_contains_port`, `test_cookie_other_port_rejected`, `test_search_without_index_409`, `test_state_drops_unknown_vaults_and_caps`.
- [ ] FAIL prüfen → umsetzen → gesamte Suite PASS.
- [ ] Commit: `"Kleinpunkte aus Stufe 2: Anker, Klammern in Links, details, Cookie je Port, Suche ohne Index, Zustand begrenzt"`

### Task 2: Fortschritt beim Einlesen

**Dateien:** `thebrain/indexer.py`, `thebrain/api.py`, `thebrain/server.py`, `thebrain/web/app.js`; Tests: `tests/test_indexer.py`, `tests/test_api.py`, `tests/test_server.py`

- `run_index(home, vault_id, progress: Callable[[int, int], None] | None = None)` meldet nach jeder Notiz (gelesen, gesamt), höchstens alle 50 Notizen und am Ende.
- `api.progress_view(home, vault_id) -> {"running": bool, "done": int, "total": int}` aus einem Speicher je Tresor, den `reindex` füllt.
- Route `GET /api/v/<id>/progress`. Die Oberfläche fragt während des Einlesens alle 500 ms ab und zeigt einen Balken („412 von 932 Notizen“), in der Einrichtung und beim Neu-Einlesen.

- [ ] **Tests:** `test_progress_callback_counts` (Aufrufe steigen, letzter = (n, n)), `test_progress_view_idle`, `test_progress_view_while_running` (Callback blockiert über ein `threading.Event`, kein `sleep`), `test_progress_route`.
- [ ] FAIL → umsetzen → PASS.
- [ ] Commit: `"Fortschritt beim Einlesen"`

### Task 3: Layout im Kern

**Dateien:** Neu `thebrain/layout.py`, `tests/test_layout.py`; Ändern `thebrain/indexer.py`

**Schnittstelle:** `compute_layout(graph: dict) -> dict`, rein (keine Datei, kein Zufall). Ergebnis:
```
{"version": 1, "center_r": 150,
 "clusters": [{"id", "label", "count", "x", "y", "r", "angle", "color": 0..11}],
 "nodes": [{"id", "x", "y", "s"}]}
```
**Regeln** (Werte wie in der Skizze, Konstanten oben in der Datei):
- Radius je Bereich `r = 16 * sqrt(count) + 10`.
- Reihenfolge im Ring: nach Größe absteigend (bei Gleichstand nach id), dann abwechselnd größter und kleinster. Wurzel-Bereich zählt wie jeder andere.
- Ringradius `R = max(Umfang / 2π, center_r + max_r * 1.15)`, Umfang = Summe `(2 * r * 1.08 + 10)`. Jeder zweite Bereich 22 nach außen, die übrigen 8 nach innen versetzt.
- Notizen je Bereich nach Rückverweisen absteigend, dann id. Position i im Sonnenblumen-Muster (Goldener Winkel), Radius `(r - 10) * sqrt((i + 0.5) / n)`, quer zum Ring 1.3-fach gestreckt, längs 1.15-fach. Kleine Verschiebung („Zittern“) aus einem Hash der Notiz-id, nicht aus `random`.
- Punktgröße `s = 1 + sqrt(in) * 0.5`.
- `color` = Platz in der Größenordnung modulo 12.
- Zahlen auf 2 Nachkommastellen runden, damit die Datei stabil bleibt.

`run_index` schreibt `layout.json` neben `graph.json` (nur bei Änderung, wie `graph.json`).

- [ ] **Tests:** `test_layout_deterministic_and_order_independent` (Knoten gemischt → gleiches Ergebnis), `test_clusters_do_not_overlap` (Abstand der Mittelpunkte ≥ Summe der Radien × 1.08 für Nachbarn im Ring), `test_nodes_inside_their_cloud`, `test_most_linked_closest_to_center`, `test_empty_graph`, `test_single_note`, `test_root_cluster_only`, `test_10000_nodes_runs` (nur Ergebnis prüfen, keine Zeitmessung; CI hat `timeout-minutes`), `test_run_index_writes_layout`.
- [ ] FAIL → umsetzen → PASS.
- [ ] Commit: `"Feste Anordnung der Wolke im Kern (layout.json)"`

### Task 4: Daten für Überblick, Vorschau und Schichten

**Dateien:** `thebrain/api.py`, `thebrain/server.py`; Tests: `tests/test_api.py`, `tests/test_server.py`

- `overview_view(home, vid) -> dict`: `{"name", "stats", "center_r", "clusters": [...layout + label], "nodes": [{"id", "title", "c": cluster-Index, "in", "x", "y", "s"}], "edges": [[i, j], ...]}`. Kanten als Index-Paare (klein bei großen Tresoren). Ohne Index → `{"indexed": false}`.
- `preview_view(home, vid, note_id) -> dict`: `{"id", "title", "path", "cluster", "tags", "excerpt", "out": [{"id","title"}], "back": [{"id","title"}]}`. `excerpt` = Text des ersten Absatzes, ohne HTML, höchstens 280 Zeichen. Liest die Datei frisch; fehlt sie → 404 wie `note_view`.
- `layers_view(home, vid) -> dict`: `{"clusters": [{"id","label","count","in": [Rückverweise je Notiz, absteigend]}], "tags": [[tag, anzahl]] (6 häufigste), "care": {"edges","broken","ambiguous","orphans","assets"}, "instructions": {"claude_md","agents_md","skills","templates"}, "connections": [Platzhalter: Claude Code, Claude API, Schlüsselbund, Paperless – alle "ab Stufe 4"], "base": {"name","notes","clusters"}}`. Regeln für „instructions“ siehe V8.
- `home_view` bleibt für die Liste.
- Routen: `GET /api/v/<id>/overview`, `/preview?id=`, `/layers`.

- [ ] **Tests:** `test_overview_view_matches_layout`, `test_overview_edges_as_indices`, `test_overview_not_indexed`, `test_preview_excerpt_plain_and_short` (Markdown und HTML im ersten Absatz → reiner Text, ≤ 280 Zeichen), `test_preview_missing_file_404`, `test_layers_counts` (Test-Tresor mit `CLAUDE.md`, `sub/SKILL.md`, `Vorlagen/a.md`, einer Waise, einem kaputten Verweis), `test_layers_tags_top6`, `test_routes_overview_preview_layers`.
- [ ] FAIL → umsetzen → PASS.
- [ ] Commit: `"Daten für Wolke, Vorschau und Schichten"`

### Task 5: Darstellung speichern, eigenes Bild, Dateien öffnen

**Dateien:** `thebrain/state.py`, `thebrain/api.py`, `thebrain/server.py`; Tests: `tests/test_api.py`, `tests/test_server.py`

- `ui-state.json` neue Schlüssel: `appearance: {"theme": "system"|"light"|"dark", "figure": "ship"|"brain"|"reaper"|"core"|"custom", "glow": "orange"|"blue", "style": "nebula"|"stars", "motion": bool}` (Standard: system, ship, orange, nebula, true) und `overview_mode: "layers"|"cloud"|"list"` (Standard cloud). Ungültige Werte → Standard.
- Eigenes Bild: `PUT /api/figure` (Kopf `Content-Type: image/png` oder `image/svg+xml`, höchstens 2 MB; PNG an der Signatur erkannt, SVG muss mit `<svg` oder `<?xml` beginnen) → `app_home/figure.png|svg`, das andere wird gelöscht. `GET /api/figure` liefert es (SVG mit der Sandbox-CSP wie Anhänge), `DELETE` entfernt es und setzt `figure` auf `ship`.
- Datei im Standardprogramm öffnen: `POST /api/v/<id>/open?path=<rel>` → `resolve_file` (gleiche Prüfungen wie Anhänge) → `opener(path)`. `opener` ist ein Parameter von `make_server` (Standard: `subprocess.run(["open", "--", path])`), im Test eine Attrappe.

- [ ] **Tests:** `test_state_appearance_defaults_and_validation`, `test_state_overview_mode`, `test_figure_upload_png_and_svg`, `test_figure_rejects_big_or_wrong_type`, `test_figure_delete_resets`, `test_open_file_calls_opener_with_checked_path`, `test_open_file_rejects_traversal` (Attrappe wird nie aufgerufen).
- [ ] FAIL → umsetzen → PASS.
- [ ] Commit: `"Darstellung speichern, eigenes Bild für die Mitte, Dateien im Standardprogramm öffnen"`

### Task 6: Oberfläche Wolke

**Dateien:** Neu `thebrain/web/overview.js`, `thebrain/web/figures.js`; Ändern `thebrain/web/index.html`, `app.js`, `app.css`; Tests: `tests/test_web_assets.py`

Übernahme aus der Skizze (Optik und Verhalten gleich, Daten jetzt aus `/overview`):
- Kopfzeile des Überblicks: Name, Kennzahlen, Umschalter **Schichten · Wolke · Liste**, „Suchen ⌘K“. Gewählte Ansicht wird in `overview_mode` gemerkt.
- Canvas mit Sternenhimmel (dunkel), Nebeln, Staub, Punkten, Beschriftung je Bereich mit Anzahl, feinen Linien Mitte → Bereich. Stil Nebel oder Sternbild.
- `figures.js`: Raumschiff, Gehirn, Reaper, Atomkern aus der Skizze; eigenes Bild über `GET /api/figure` als `<img>`.
- Maus über Punkt: Titel und Bereich. Maus über Figur: Popup mit Tresor-Name und Kennzahlen. Klick auf Punkt: Vorschau rechts (`/preview`), schmal als Blatt von unten. Doppelklick oder „In Leseansicht öffnen“: `#/n/<id>`. Zurück führt zur Wolke an dieselbe Stelle (Ausschnitt und Zoom für die Sitzung gemerkt).
- Mausrad zoomt um den Zeiger, Ziehen verschiebt, Doppelklick ins Leere setzt zurück. Tasten: Esc schließt die Vorschau, `+`/`-`/`0` zoomen.
- Zeichnen: nur sichtbare Punkte, Staub höchstens 2,2 × Notizen + 60 je Bereich und insgesamt höchstens 20.000, Bewegung höchstens 30 Bilder/s, Stillstand bei `document.hidden` und bei „Bewegung aus“ (dann nur bei Änderungen zeichnen).
- Titel und Namen nur über `textContent` bzw. `fillText`, nie als HTML.

- [ ] **Tests:** `test_index_references_existing_files` (erweitert um die neuen Dateien), `test_no_external_urls_in_web`, `test_no_inline_script_or_style`, `test_no_innerhtml_with_titles` (einfache Textsuche: `innerHTML` nur mit `esc(`).
- [ ] **Sichtprüfung:** `python3 -m thebrain serve --open` mit einem Test-Tresor aus `tests/helpers.py` plus einem erzeugten Tresor mit 2.000 Notizen; Screenshots dunkel/hell, alle Figuren, per Playwright (nur zur eigenen Kontrolle). CPU bei „Bewegung aus“ beobachten.
- [ ] Commit: `"Überblick als Wolke mit Figuren, Vorschau und Umschalter"`

### Task 7: Oberfläche Schichten und Liste

**Dateien:** `thebrain/web/overview.js`, `app.css`

- Schichten aus `/layers` wie in der Skizze: Kugel-Säulen (Größe der Kugel nach Rückverweisen, höchste Säule passt immer hinein), darunter Tags, Pflege, Anweisungen, Anbindungen (blass, „ab Stufe 4“, mit Paperless), Fundament mit Figur. Klick auf eine Säule → Wolke, Zoom auf den Bereich, dessen meistverlinkte Notiz gewählt.
- Klick auf „ins Leere“ oder „ohne Rückverweis“ zeigt die betroffenen Notizen als Liste (aus `graph.json`: `broken`, `nodes` mit `in = 0`).
- Liste = bisherige Bereichs-Karten aus `/home`.

- [ ] Sichtprüfung wie Task 6. – Commit: `"Schichten und Liste im Überblick"`

### Task 8: Einstellungen Darstellung, Hell/Dunkel, Bereichsart, PDF

**Dateien:** `thebrain/web/app.js`, `app.css`, `index.html`

- CSS umbauen: Farben für dunkel gelten bei `:root[data-theme="dark"]` und bei `prefers-color-scheme: dark` ohne `data-theme="light"`. Die App setzt `data-theme` aus `appearance.theme`.
- Seitenleiste unten: Schalter System · Hell · Dunkel.
- Neue Seite `#/einstellungen/darstellung`: Erscheinung, Figur (mit kleiner Vorschau je Figur), eigenes Bild wählen/entfernen, Leuchtfarbe, Stil, Bewegung.
- Tresor-Einstellungen: „Bereiche bilden nach: Ordnern / Tags“ (`cluster_mode`, über `update_vault`; Wert in `validate` prüfen).
- Links auf PDF (`a.file`) rufen `POST /open` auf statt zu navigieren.
- Hülle informieren: `window.webkit.messageHandlers.thebrain.postMessage({cmd: "setAppearance", theme})`.
- Neue Hülle-Schnittstelle: `window.TheBrain.folderDropped(path)` → prüft über `GET /api/vaults` ob schon eingebunden (dann wechseln), sonst `#/einrichtung` mit vorausgefülltem Pfad und Namen.

- [ ] **Tests:** `test_update_vault_cluster_mode` (Python, `folder`/`tag`, sonst `ValueError`). Rest Sichtprüfung.
- [ ] Commit: `"Einstellungen Darstellung, Hell/Dunkel-Schalter, Bereiche nach Tags, PDF im Standardprogramm"`

### Task 9: Hülle: Ordner ziehen, Erscheinung, Datei-Dialog

**Dateien:** `mac/Sources/main.swift`, `mac/Info.plist`, `thebrain/__init__.py` (`__version__ = "0.3.0"`); Tests: `tests/test_mac_files.py`

- Ordner aufs Fenster ziehen: Unterklasse von `WKWebView`, die bei Datei-URLs `draggingEntered`/`performDragOperation` selbst behandelt. Ordner → `TheBrain.folderDropped(path)`. Datei → Hinweis in der Oberfläche. Mehrere → der erste, mit Hinweis.
- Ordner aufs Dock-Symbol: `Info.plist` `CFBundleDocumentTypes` mit `LSItemContentTypes = public.folder`, Rolle `Viewer`, Rang `Alternate`; `application(_:open:)` → Fenster nach vorn, `folderDropped`. Kommt das vor dem Start des Kerns, merkt die Hülle den Pfad und reicht ihn nach dem Laden weiter.
- `setAppearance` → `NSApp.appearance` = `nil` / `.aqua` / `.darkAqua` (Titelleiste passt dann).
- `WKUIDelegate` `runOpenPanelWith` für das Datei-Feld „Eigenes Bild“ (nur PNG und SVG).
- Fenster verdeckt/minimiert: nichts weiter nötig, die Oberfläche hört auf `visibilitychange`.

- [ ] **Tests:** `test_info_plist_accepts_folders` (plistlib: Dokumenttyp `public.folder` vorhanden), `test_version_is_0_3_0`. Übersetzen und Start prüft der Mac-Job.
- [ ] Commit: `"Hülle: Ordner aufs Fenster oder Dock ziehen, Erscheinung, Datei-Dialog; Version 0.3.0"`

### Task 10: CI, Anleitung, Abschluss

- [ ] README: Abschnitt „Überblick“ (Ansichten, Figuren, Darstellung), Hinweis Ordner ziehen.
- [ ] Push auf den Arbeitszweig, CI komplett grün (alle Jobs inkl. Mac-Job). Nicht nach `main`.
- [ ] Draft-PR mit Bericht: erledigt, Abweichungen, nur automatisch geprüft, Abnahme-Liste.
- [ ] Commit: `"Anleitung für Stufe 3"`

---

## Nicht in Stufe 3

- Bereiche nach Verlinkung (Gruppen aus dem Verweisnetz).
- Widerspruchserkennung, Kommentieren, Vorplanung, Prompt-Generator, Anbindungen (Stufe 4, inkl. Paperless falls nötig).
- Restpunkte aus Stufe 1 ohne Bezug zum Überblick: iCloud-Dateien, die nur in der Cloud liegen („dataless“), Zählung unlesbarer Unterordner.

## Abnahme Stufe 3 (auf dem Mac)

1. `sh mac/build.sh install` läuft durch, die App startet mit Version 0.3.0 (Über-Fenster).
2. Startseite ist die Wolke: schwarzer Sternenhimmel, in der Mitte AI_OS als kleine Wolke in der Leuchtfarbe mit feinem Ring (Größe nach den Notizen direkt in AI_OS), die Bereiche als farbige Nebel im Kreis darum, feine Linien von der Mitte zu den Bereichen. Namen ohne Zahlen; mit „Zahlen in der Wolke: An“ erscheinen die Zahlen und stimmen mit der Seitenleiste überein. Das Raumschiff steht oben in der Seitenleiste.
3. Zweimal neu einlesen (⌘R): jede Notiz bleibt an derselben Stelle.
4. Maus über die Tresor-Wolke in der Mitte: Popup mit Kennzahlen. Maus über einen Punkt: Titel. Klick: Vorschau rechts mit Anfang der Notiz und Verweisen. Doppelklick: Leseansicht; ⌘[ und die Zurück-Taste der Maus führen zurück zur Wolke an dieselbe Stelle, die Vor-Taste wieder zur Notiz.
5. Umschalter Schichten · Wolke · Liste: jede Ansicht erscheint, Klick auf eine Kugel-Säule springt zum Bereich in der Wolke. Nach Neustart ist die zuletzt gewählte Ansicht wieder da.
6. Einstellungen → Darstellung: alle Figuren (wechseln das Bild oben in der Seitenleiste), Leuchtfarbe, Nebel/Sternbild, Bewegung aus (Aktivitätsanzeige: CPU der App geht gegen 0). Eigenes PNG als Figur wählen und wieder entfernen.
7. Hell/Dunkel unten in der Seitenleiste: Hell zeigt die Wolke hell ohne Sterne, die Titelleiste des Fensters wechselt mit. „System“ folgt wieder macOS.
8. Einen Ordner aus dem Finder aufs Fenster ziehen: Einrichtung mit fertigem Pfad, erst „Einbinden“ bindet ein. Dasselbe aufs Dock-Symbol. AI_OS erneut ziehen: die App wechselt nur zum Tresor.
9. Tresor-Einstellungen: Bereiche nach Tags, neu einlesen: die Wolke zeigt Tag-Bereiche.
10. Kleinpunkte: Wikipedia-Link mit Klammern funktioniert; PDF-Link öffnet in Vorschau; eine Notiz mit offenem `<details>` zeigt den Rest; erstes Einlesen eines großen Ordners zeigt einen Balken; Suche ohne Index zeigt den Hinweis.
11. App beenden: `pgrep -fl "thebrain serve"` zeigt nichts. Ebenso nach `pkill -TERM -x TheBrain` (die App startet nicht neu) und nach Sofort beenden in der Aktivitätsanzeige (der Kern verschwindet nach etwa einer Sekunde).
