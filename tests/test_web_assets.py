import json
import re
import shutil
import subprocess
import unittest
from pathlib import Path

WEB = Path(__file__).resolve().parent.parent / "thebrain" / "web"
JS_FILES = sorted(p.name for p in WEB.glob("*.js"))


def strip_comments(text: str, suffix: str) -> str:
    text = re.sub(r"/\*.*?\*/", "", text, flags=re.S)
    if suffix == ".html":
        text = re.sub(r"<!--.*?-->", "", text, flags=re.S)
    if suffix == ".js":
        text = re.sub(r"(^|[^:\\])//[^\n]*", r"\1", text)
    return text


class WebAssetTests(unittest.TestCase):
    def test_index_references_existing_files(self):
        html = (WEB / "index.html").read_text(encoding="utf-8")
        refs = re.findall(r'(?:src|href)="([^"#][^"]*)"', html)
        self.assertIn("/static/app.js", refs)
        self.assertIn("/static/app.css", refs)
        self.assertIn("/static/overview.js", refs)
        self.assertIn("/static/figures.js", refs)
        self.assertIn("/static/planner.js", refs)
        self.assertLess(refs.index("/static/planner.js"), refs.index("/static/app.js"))
        self.assertLess(refs.index("/static/setup.js"), refs.index("/static/app.js"))
        self.assertLess(refs.index("/static/pages.js"), refs.index("/static/app.js"))
        # Reihenfolge: Figuren und Überblick vor app.js (alle mit defer)
        self.assertLess(refs.index("/static/figures.js"), refs.index("/static/app.js"))
        self.assertLess(refs.index("/static/overview.js"), refs.index("/static/app.js"))
        for ref in refs:
            self.assertTrue(ref.startswith("/static/"), ref)
            self.assertTrue((WEB / ref[len("/static/"):]).is_file(), ref)

    def test_no_external_urls_in_web(self):
        for p in WEB.iterdir():
            text = strip_comments(p.read_text(encoding="utf-8"), p.suffix)
            text = text.replace('"http://www.w3.org/2000/svg"', "")  # Namensraum für SVG-Elemente, kein Netzzugriff
            self.assertNotRegex(text, r"https?://", p.name)
            self.assertNotIn("@import", text, p.name)

    def test_no_inline_script_or_style(self):
        html = (WEB / "index.html").read_text(encoding="utf-8")
        for tag in re.findall(r"<script\b[^>]*>", html):
            self.assertIn("src=", tag)
        self.assertNotRegex(html, r"<script\b[^>]*>\s*[^<\s]")
        self.assertNotIn("<style", html)
        for p in WEB.iterdir():
            text = p.read_text(encoding="utf-8")
            self.assertNotIn("style=", text, p.name)
            self.assertNotRegex(text, r"\bon[a-z]+=\"", p.name)
        for name in JS_FILES:
            js = (WEB / name).read_text(encoding="utf-8")
            self.assertNotIn("eval(", js, name)
            self.assertNotIn("confirm(", js, name)
            self.assertNotIn("localStorage", js, name)
            self.assertNotIn("new Function", js, name)

    def test_no_innerhtml_with_titles(self):
        # Titel und Namen nur über textContent/fillText. Ausnahmen in app.js: HTML, das der Kern erzeugt und bereinigt.
        for name in (n for n in JS_FILES if n != "app.js"):
            text = (WEB / name).read_text(encoding="utf-8")
            self.assertNotIn("innerHTML", text, name)
            self.assertNotIn("insertAdjacentHTML", text, name)
            self.assertNotIn("outerHTML", text, name)
        allowed = ("content.innerHTML = n.html;", "snip.innerHTML = h.snippet_html;")
        for line in (WEB / "app.js").read_text(encoding="utf-8").splitlines():
            if "innerHTML" in line:
                self.assertTrue(any(a in line for a in allowed) or "esc(" in line, line.strip())
        self.assertNotIn("insertAdjacentHTML", (WEB / "app.js").read_text(encoding="utf-8"))

    def test_web_has_care_page(self):
        html = (WEB / "index.html").read_text(encoding="utf-8")
        refs = re.findall(r'src="([^"]+)"', html)
        self.assertIn("/static/care.js", refs)
        self.assertLess(refs.index("/static/care.js"), refs.index("/static/app.js"))
        app = (WEB / "app.js").read_text(encoding="utf-8")
        care = (WEB / "care.js").read_text(encoding="utf-8")
        self.assertIn('"#/pflege/widersprueche"', app)
        self.assertIn('h.startsWith("#/pflege")', app)
        self.assertIn("window.TBCare.page", app)
        self.assertIn("window.TBCare.staleText(n, new Date())", app)  # K6: „heute“ aus der Oberfläche
        self.assertIn("careFields.values()", app)
        self.assertIn('vpath("care")', care)
        self.assertIn('vpath("care/conflicts")', care)
        for k in ("duplicates", "missing", "stale", "empty", "conflicts"):
            self.assertIn('"' + k + '"', care)
            self.assertIn('"' + k + '"', (WEB / "overview.js").read_text(encoding="utf-8"))
        self.assertNotIn('method: "POST"', care)

    def test_web_has_comment_ui(self):
        html = (WEB / "index.html").read_text(encoding="utf-8")
        refs = re.findall(r'src="([^"]+)"', html)
        self.assertLess(refs.index("/static/comments.js"), refs.index("/static/app.js"))
        app = (WEB / "app.js").read_text(encoding="utf-8")
        js = (WEB / "comments.js").read_text(encoding="utf-8")
        self.assertIn("window.TBComments.forNote", app)
        self.assertIn('e.code === "KeyM"', app)  # ⌥⌘M
        self.assertIn("comment: () => commentSelection()", app)  # für das Menü der Hülle
        self.assertIn('h.startsWith("#/kommentare")', app)
        self.assertIn('"contextmenu"', js)
        self.assertIn('e.key === "Enter" && e.metaKey', js)  # ⌘↩ speichert
        self.assertIn('vpath("comments")', js)
        self.assertIn('vpath("comments/all?status="', js)
        self.assertIn("com-mark", js)
        for word in ("Bearbeiten", "Erledigt", "Verwerfen", "Wieder öffnen", "losgelöst"):
            self.assertIn(word, js)
        self.assertNotIn('"DELETE"', js)

    def test_web_has_check_report(self):
        html = (WEB / "index.html").read_text(encoding="utf-8")
        self.assertIn("/static/check.js", re.findall(r'src="([^"]+)"', html))
        self.assertIn('id="tb-check"', html)
        js = (WEB / "check.js").read_text(encoding="utf-8")
        for part in ('vpath("check/estimate")', 'vpath("check/start")', 'vpath("check")', '"/api/checks/active"',
                     "/finding/${f.n}/comment", "/finding/${f.n}/ignore", 'vpath("check/ignored")',
                     "Geändertes prüfen (", "Als Kommentar übernehmen", "Kein Widerspruch", "Ausgeblendete Funde (",
                     "wieder zeigen", "Als Markdown kopieren", "Abbrechen"):
            self.assertIn(part, js)
        app = (WEB / "app.js").read_text(encoding="utf-8")
        for part in ('"#/pruefung/"', "Auf Widersprüche prüfen", "TBCheck.watcher", 'head: "Prüfung fertig"'):
            self.assertIn(part, app)
        swift = (WEB.parent.parent / "mac" / "Sources" / "main.swift").read_text(encoding="utf-8")
        self.assertIn('body["head"]', swift)

    @unittest.skipUnless(shutil.which("node"), "node fehlt")
    def test_report_markdown_copy_format(self):
        rep = {"started": "2030-03-04T10:00:01", "status": "done", "done": 2, "total": 3, "dropped": 1, "hidden": 0,
               "failed": [{"note": "wiki/X.md", "error": "Zeitüberschreitung"}],
               "findings": [{"a": {"path": "wiki/Haus.md", "line": 6, "quote": "drei Zimmer"},
                             "b": {"path": "wiki/Garten.md", "line": 3, "quote": "vier Zimmer"},
                             "explanation": "Zimmerzahl.", "certainty": "hoch", "state": "uebernommen"}]}
        code = ("global.window = {}; require(%s); process.stdout.write(window.TBCheck.reportMarkdown(%s));"
                % (json.dumps(str(WEB / "check.js")), json.dumps(rep)))
        out = subprocess.run(["node", "-e", code], capture_output=True, text=True, timeout=30, check=True).stdout
        self.assertEqual(out, "# Prüfbericht vom 04.03.2030, 10:00\n\n"
                              "2 von 3 Notizen geprüft · fertig · 1 Funde\n\n"
                              "## 1. [[wiki/Haus]] ↔ [[wiki/Garten]] (Sicherheit: hoch)\n\n"
                              "- A, Zeile 6: „drei Zimmer“\n- B, Zeile 3: „vier Zimmer“\n\nZimmerzahl.\n\n"
                              "_Als Kommentar übernommen_\n\n1 Funde ohne Beleg verworfen.\n"
                              "Fehlgeschlagen: wiki/X.md – Zeitüberschreitung\n")

    def test_web_has_task_open_and_fits(self):
        pages = (WEB / "pages.js").read_text(encoding="utf-8")
        for part in ('vpath("task/open")', "Erledigte zeigen", '"tasks" + (showDone ? "?done=1" : "")'):
            self.assertIn(part, pages)
        app = (WEB / "app.js").read_text(encoding="utf-8")
        self.assertIn('vpath("suggest-target?note="', app)
        self.assertIn('"Passt zu: "', app)
        self.assertIn("open(prefill)", (WEB / "entry.js").read_text(encoding="utf-8"))

    def test_web_has_calendar(self):
        html = (WEB / "index.html").read_text(encoding="utf-8")
        self.assertIn("/static/calendar.js", re.findall(r'src="([^"]+)"', html))
        js = (WEB / "calendar.js").read_text(encoding="utf-8")
        for part in ('"/api/calendar/day?date="', '"/api/calendar/settings"', 'vpath("calendar/append?id="',
                     "Als Liste einfügen", "Zugriff erlauben", 'cmd: "calendarAccess"', 'cmd: "openCalendar"',
                     "Systemeinstellungen → Datenschutz & Sicherheit → Kalender"):
            self.assertIn(part, js)
        app = (WEB / "app.js").read_text(encoding="utf-8")
        for part in ('"/api/calendar/search?vault="', '"#/einstellungen/kalender"', '"/api/calendar/refresh"',
                     "calendarAccess(granted)", '"Termine"'):
            self.assertIn(part, app)

    def test_web_has_revise_panel(self):
        js = (WEB / "comments.js").read_text(encoding="utf-8")
        for part in ('vpath("revise/propose")', 'vpath("revise/accept")', 'vpath("revise/cancel")', 'vpath("revise/handoff")',
                     "Kommentare umsetzen (", "Als Auftrag im Hintergrund", "Übernehmen", "Nochmal", "Verwerfen", "Abbrechen"):
            self.assertIn(part, js)
        runs = (WEB / "runs.js").read_text(encoding="utf-8")
        self.assertIn('"/comments-done"', runs)
        self.assertIn("Kommentare als erledigt markieren", runs)
        entry = (WEB / "entry.js").read_text(encoding="utf-8")
        self.assertIn('class: "d-word"', entry)  # K4
        self.assertIn("window.TBEntry.diffLine", (WEB / "pages.js").read_text(encoding="utf-8"))
        app = (WEB / "app.js").read_text(encoding="utf-8")
        self.assertIn('"/undo"', app)  # K5
        self.assertIn("5 * 60 * 1000", app)
        self.assertIn("undoToast", (WEB / "pages.js").read_text(encoding="utf-8"))
        self.assertIn("undoToast", entry)

    def test_web_has_review_page(self):
        app = (WEB / "app.js").read_text(encoding="utf-8")
        pages = (WEB / "pages.js").read_text(encoding="utf-8")
        self.assertIn('"#/wiedervorlage"', app)
        self.assertIn("reviewControl", app)
        for when in ('"morgen"', '"woche"', '"monat"', '"entfernen"'):
            self.assertIn(when, app)
        self.assertIn("async function review(", pages)
        self.assertIn("Überfällig", pages)
        self.assertIn('"Erledigt"', pages)

    def test_web_has_small_features(self):
        app = (WEB / "app.js").read_text(encoding="utf-8")
        pages = (WEB / "pages.js").read_text(encoding="utf-8")
        for name in ("dailyNote", "openInEditor", "findInNote", "openFind", "showPeek", '"#/aufgaben"', '"#/zuletzt"'):
            self.assertIn(name, app)
        for name in ("async function tasks(", "async function recent(", "async function backups("):
            self.assertIn(name, pages)
        # Markieren beim Suchen nur über DOM-Knoten, nie über HTML-Text
        self.assertIn("splitText", app)

    def test_web_has_entry_panel(self):
        html = (WEB / "index.html").read_text(encoding="utf-8")
        refs = re.findall(r'src="([^"]+)"', html)
        self.assertLess(refs.index("/static/entry.js"), refs.index("/static/app.js"))
        app = (WEB / "app.js").read_text(encoding="utf-8")
        js = (WEB / "entry.js").read_text(encoding="utf-8")
        self.assertIn("TBEntry.panel", app)
        self.assertIn("openEntry", app)
        self.assertIn('"#/einstellungen/claude"', app)
        for part in ("Mit KI einarbeiten", "Unten anhängen", "Uhrzeit voranstellen", "Übernehmen", "Nochmal",
                     "Verwerfen", "Abbrechen", '"/api/entry/cancel"', 'entry/propose', 'entry/accept', 'entry/append',
                     "Mit Claude-API einarbeiten", "e.metaKey"):
            self.assertIn(part, js)
        # Übernehmen schickt nur Kennung und Fingerabdruck, nie den Text des Vorschlags
        accept = js.split("async function accept()")[1].split("async function append()")[0]
        self.assertIn('vpath("entry/accept?id=" + enc(n.id)), current)', accept)
        self.assertIn("current = { id: r.id, expected: r.expected };", js)

    def test_shell_api_exposed(self):
        js = (WEB / "app.js").read_text(encoding="utf-8")
        for name in ("openSearch", "folderPicked", "folderDropped", "notice", "reindex", "windowFocused", "setAppearance"):
            self.assertIn(name, js)

    def test_overview_limits(self):
        js = (WEB / "overview.js").read_text(encoding="utf-8")
        self.assertRegex(js, r"DUST_MAX = 20000;")
        self.assertRegex(js, r"FPS = 30;")
        self.assertIn("document.hidden", js)
        self.assertIn("prefers-reduced-motion", (WEB / "app.js").read_text(encoding="utf-8"))
        for v in ("layers", "cloud", "list"):
            self.assertIn(f'"{v}"', js)

    def test_stars_tile_fills_screen(self):
        # Stufe 8a: Sterne auf einer Kachel in Bildschirm-Koordinaten, nicht mehr in Wolken-Koordinaten
        js = (WEB / "overview.js").read_text(encoding="utf-8")
        self.assertIn("TILE = 1024;", js)
        self.assertIn("STARS_MAX = 4000;", js)
        self.assertIn("STAR_PARALLAX = 0.15;", js)
        self.assertNotIn("world * 4", js)
        self.assertIn("appearance().shooting", js)
        self.assertIn('rng("schnuppe:"', js)
        app = (WEB / "app.js").read_text(encoding="utf-8")
        self.assertIn('"Sternschnuppe"', app)
        self.assertIn('stars: "normal", shooting: true', app)

    def test_web_has_trash_mark(self):
        # Stufe 8a (V5–V7, K2): vormerken wie Favoriten, nur in ui-state.json
        app = (WEB / "app.js").read_text(encoding="utf-8")
        for needle in ("function toggleTrashMark(", "S.ui.trash_marks", '"Zum Löschen"', "trash-band", '"Zum Löschen vormerken"',
                       'e.key === "Backspace"', "oncontextmenu", "trashMark()", "function commandHits("):
            self.assertIn(needle, app)
        self.assertIn("host.trashMarks", (WEB / "overview.js").read_text(encoding="utf-8"))
        self.assertIn(".t-row.marked", (WEB / "app.css").read_text(encoding="utf-8"))

    def test_sidebar_after_acceptance_8a(self):
        # Abnahme 8a: ein Knopf für Einstellungen (Profil), Baum behält Platz, Pfad gekürzt statt verdeckt, farbige Symbole
        html = (WEB / "index.html").read_text(encoding="utf-8")
        app = (WEB / "app.js").read_text(encoding="utf-8")
        css = (WEB / "app.css").read_text(encoding="utf-8")
        self.assertNotIn('id="tb-gear"', html)
        self.assertIn('id="tb-profile" href="#/einstellungen"', html)
        self.assertIn(".tree { flex: 1 1 0; min-height: 160px;", css)
        self.assertIn(".side-menu { flex: 0 1 auto; min-height: 0; overflow: auto;", css)
        self.assertIn(".side-menu .side-lists { max-height: 28vh; overflow: auto; }", css)
        self.assertIn('"quick-btn q-" + ic', app)
        self.assertIn(".quick-btn.q-plus svg", css)
        self.assertIn('parts.join(" / ")', app)

    def test_command_hits_after_notes_and_word_prefix(self):
        # Review: Befehle nie vor Notiz-Treffern (Enter öffnet weiter die beste Notiz), Treffer nur ab 3 Zeichen am Wortanfang
        app = (WEB / "app.js").read_text(encoding="utf-8")
        self.assertIn("found.concat(commandHits(q))", app)
        self.assertNotIn("commandHits(q).concat(found)", app)
        self.assertIn("COMMAND_MIN_CHARS = 3", app)

    def test_web_has_trash_page(self):
        # Stufe 8a (V8–V13, K1): Löschliste mit eigenem Bestätigungsfenster, ohne Browser-Dialog
        pages = (WEB / "pages.js").read_text(encoding="utf-8")
        for needle in ("async function trashList(", 'vpath("trash/preview")', 'vpath("trash/remove")', 'vpath("trash/undo")',
                       "tb-modal", "In den Papierkorb", "Zurücknehmen", "nur in der Mac-App",
                       "with_attachments", "Verweise hierher", "#/hilfe/loeschen"):
            self.assertIn(needle, pages)
        self.assertNotRegex(strip_comments(pages, ".js"), r"\b(confirm|alert|prompt)\(")
        self.assertIn('"#/loeschen"', (WEB / "app.js").read_text(encoding="utf-8"))
        care = (WEB / "care.js").read_text(encoding="utf-8")
        self.assertIn("Alle vormerken", care)
        self.assertIn("ctx.markIds(", care)

    def test_web_has_setup_prompt(self):
        # Stufe 8a (V15–V19, K7): Einrichtungs-Prompt in Einstellungen, Assistent und ⌘K
        setup = (WEB / "setup.js").read_text(encoding="utf-8")
        for needle in ("async function promptPage(", 'vpath("setup-prompt")', 'vpath("setup-prompt/handoff")',
                       'vpath("setup-prompt/last")', "Letzten Prompt zeigen", "In Claude Code öffnen", "Kopieren",
                       "Erst-Einrichtung", "Nachjustieren", "#/hilfe/einrichtungs-prompt"):
            self.assertIn(needle, setup)
        app = (WEB / "app.js").read_text(encoding="utf-8")
        self.assertIn('href: "#/einrichtungs-prompt"', app)
        self.assertIn('location.hash = "#/einrichtungs-prompt";  // letzter Schritt', app)
        self.assertIn('title: "Einrichtungs-Prompt"', app)

    def test_vault_in_center_figure_only_decoration(self):
        js = (WEB / "overview.js").read_text(encoding="utf-8")
        # Die Mitte der Wolke ist die Tresor-Wolke; die Figur wird dort nicht mehr gezeichnet
        self.assertNotIn("TBFigures.draw(", js)
        self.assertIn("c.center", js)

    def test_cloud_labels_without_counts(self):
        # Die Zahlen stehen schon in der Seitenleiste neben den Ordnern; in der Wolke nur die Namen
        js = (WEB / "overview.js").read_text(encoding="utf-8")
        # … außer der Schalter „Zahlen in der Wolke“ ist an (Standard: aus)
        self.assertIn('const txt = appearance().counts ? c.label + "  " + fmt(c.count) : c.label;', js)
        self.assertIn('"Zahlen in der Wolke"', (WEB / "app.js").read_text(encoding="utf-8"))
        self.assertIn("counts: false", (WEB / "app.js").read_text(encoding="utf-8"))

    def test_dark_theme_follows_switch(self):
        css = (WEB / "app.css").read_text(encoding="utf-8")
        self.assertIn(':root[data-theme="dark"]', css)
        self.assertIn(':root:not([data-theme="light"])', css)


class PromptUiTests(unittest.TestCase):
    def test_key_field_never_prefilled_or_shown(self):
        js = (WEB / "planner.js").read_text(encoding="utf-8")
        self.assertIn('type: "password"', js)
        self.assertIn('autocomplete: "off"', js)
        self.assertIn('keyIn.value = ""', js)  # Feld wird nach dem Eintragen geleert
        self.assertIn("window.TBPlanner = { list, edit, prompt: promptView, project: projectView, settings: settingsView", js)


class AbnahmeStufe4Tests(unittest.TestCase):
    def js(self, name="app.js"):
        return (WEB / name).read_text(encoding="utf-8")

    def test_a5_brain_is_default_figure(self):
        app = self.js()
        self.assertIn('figure: "brain"', app)
        self.assertIn('const FIGURES = [["brain", "Gehirn"]', app)
        self.assertNotIn('"ship" : a.figure', app)  # Ersatz bei fehlendem eigenem Bild ist das Gehirn
        self.assertNotIn('drawBox("ship"', self.js("overview.js"))

    def test_a9_scheme_change_redraws_everything(self):
        # Die Hülle stellt Hell/Dunkel erst nach der Nachricht um; erst dann stimmt prefers-color-scheme.
        # Deshalb zeichnet der Wechsel des Schemas Überblick und Vorschaubilder neu (die Figur oben links ist seit 0.10.1 raus).
        app = self.js()
        self.assertIn('mqDark.addEventListener("change", schemeChanged);', app)
        body = app.split("function schemeChanged()", 1)[1].split("\n  }", 1)[0]
        for call in ("S.overview.appearanceChanged()", "S.previews()"):
            self.assertIn(call, body)
        self.assertIn("S.previews = drawPreviews;", app)

    def test_a11_base_text_honest_about_writing(self):
        ov = self.js("overview.js")
        self.assertNotIn("liest nur und ändert nichts", ov)
        self.assertIn("schreibt nur, wenn du es auslöst, und löscht nur nach Bestätigung in den Papierkorb", ov)

    def test_a1_random_button_optional(self):
        app = self.js()
        self.assertIn("random: false", app)  # Standard: aus
        self.assertIn('appearance().random ? btn("dice", "Zufällig"', app)
        self.assertIn('"Knopf „Zufällig“ in der Seitenleiste"', app)
        # Abnahme Stufe 5: jeder Knopf der Seitenleiste lässt sich ausblenden
        self.assertIn('"Knöpfe in der Seitenleiste"', app)
        for key in ("capture", "daily", "review", "plans", "tasks", "recent", "orphans", "backups"):
            self.assertIn(f'show("{key}", btn(', app)
        self.assertIn('e.key.toLowerCase() === "r") { e.preventDefault(); randomNote(); }', app)  # ⇧⌘R bleibt

    def test_a3_collapse_expand_all_remembered(self):
        app = self.js()
        html = (WEB / "index.html").read_text(encoding="utf-8")
        self.assertIn('id="tb-tree-tools"', html)
        self.assertIn('"Alles einklappen"', app)
        self.assertIn('"Alles ausklappen"', app)
        self.assertIn("function rememberOpen()", app)
        self.assertIn("S.ui.open_folders[S.active] = [...S.open]", app)
        self.assertIn("window.TBOverview.icon", app)

    def test_a4_menu_block_separate_from_vault(self):
        html = (WEB / "index.html").read_text(encoding="utf-8")
        menu = html.split('<nav class="side-menu"', 1)[1].split("</nav>", 1)[0]
        self.assertIn('id="tb-quick"', menu)
        self.assertIn('id="tb-lists"', menu)
        self.assertNotIn('id="tb-tree"', menu)
        self.assertLess(html.index('class="side-menu"'), html.index('class="side-tree-title">Tresor<'))
        app = self.js()
        for ic in ('"plus"', '"plan"', '"orphan"', '"dice"', '"star"', '"clock"'):
            self.assertIn(ic, app)
        css = (WEB / "app.css").read_text(encoding="utf-8")
        self.assertRegex(css, r"\.side-menu \{[^}]*background")

    def test_a6_profile_button_replaces_footer(self):
        html = (WEB / "index.html").read_text(encoding="utf-8")
        self.assertIn('id="tb-profile"', html)
        self.assertNotIn('id="tb-theme"', html)  # Hell/Dunkel steht jetzt unter „Profil & Darstellung“
        self.assertNotIn('class="side-foot"', html)
        app = self.js()
        self.assertIn("function renderProfile()", app)
        self.assertIn('"Profil & Darstellung"', app)
        self.assertIn('"/api/avatar"', app)
        self.assertIn("image/jpeg", app)

    def test_a2_overview_nav_always_visible(self):
        html = (WEB / "index.html").read_text(encoding="utf-8")
        bar = html.split('<header class="bar">', 1)[1].split("</header>", 1)[0]
        self.assertIn('id="tb-ov-nav"', bar)
        app = self.js()
        self.assertIn("function showOverview(m)", app)
        self.assertIn("modeNav: S.modeNav", app)
        self.assertIn("showOverview,", app)  # für die Menüs der Hülle
        self.assertRegex(app, r'e\.metaKey && \["1", "2", "3"\]\.includes\(e\.key\)')
        ov = self.js("overview.js")
        self.assertNotIn('host.segmented(MODES', ov)  # die Leiste gehört jetzt der App, nicht dem Überblick
        self.assertIn("setMode,", ov)

    def test_a7_a8_layers_expand_and_key_state(self):
        ov = self.js("overview.js")
        for call in ('showTag(t, n)', 'showCare("ambiguous")', 'showCare("assets")', 'showIns("claude_md")',
                     'showIns("templates")', "showCon(c)"):
            self.assertIn(call, ov)
        self.assertNotIn("ab Stufe 4", ov)
        self.assertIn('icon("check")', ov)
        pl = self.js("planner.js")
        self.assertIn('"Schlüssel hinterlegt"', pl)
        self.assertIn('window.TBOverview.icon(s.key ? "check" : "dot")', pl)


    def test_web_has_run_page(self):
        html = (WEB / "index.html").read_text(encoding="utf-8")
        refs = re.findall(r'src="([^"]+)"', html)
        self.assertLess(refs.index("/static/runs.js"), refs.index("/static/app.js"))
        self.assertIn('id="tb-run"', html)
        app = (WEB / "app.js").read_text(encoding="utf-8")
        js = (WEB / "runs.js").read_text(encoding="utf-8")
        planner = (WEB / "planner.js").read_text(encoding="utf-8")
        for part in ('"#/lauf/"', '"#/laeufe"', "TBRuns.page", "TBRuns.list", "TBRuns.watcher", 'cmd: "runDone"'):
            self.assertIn(part, app)
        for part in ('"/api/runs/active"', '"/cancel"', '"/reply"', '"/terminal"', "Im Terminal fortsetzen",
                     "Vorher/Nachher ansehen", "Antwort oder weiterer Auftrag", "Abgelehnt", "Geänderte Dateien",
                     "Claude arbeitet …", "setTimeout(poll, 1000)", "onLeave"):
            self.assertIn(part, js)
        # Übergabe: Wahl Terminal/Hintergrund und Rechte-Stufe, beides geht an den Kern
        for part in ('"Im Terminal"', '"Im Hintergrund"', '"Nur lesen"', '"Notizen bearbeiten"', '"Mit Befehlen"',
                     "mode, level: levelSel.value"):
            self.assertIn(part, planner)


    def test_sidebar_wordmark_instead_of_figure(self):
        # 0.10.1: die kleine Figur oben links ist raus, dort steht ein Schriftzug
        html = (WEB / "index.html").read_text(encoding="utf-8")
        self.assertIn('<div class="side-brand" id="tb-brand">The Brain</div>', html)
        self.assertNotIn("tb-emblem", html)
        self.assertNotIn("drawEmblem", (WEB / "app.js").read_text(encoding="utf-8"))
        self.assertIn(".side-brand {", (WEB / "app.css").read_text(encoding="utf-8"))

    def test_area_page_wired(self):
        app = (WEB / "app.js").read_text(encoding="utf-8")
        setup = (WEB / "setup.js").read_text(encoding="utf-8")
        self.assertIn('return { view: "areas" }', app)
        self.assertIn('window.TBSetup.areaPage($("tb-view"), pagesCtx())', app)
        self.assertIn('href: "#/wissensgebiete" }, "Neues Wissensgebiet …"', app)
        self.assertIn('vpath("areas/apply")', setup)
        self.assertIn('href: "#/hilfe/wissensgebiete"', setup)

    def test_web_can_tick_tasks(self):
        pages = (WEB / "pages.js").read_text(encoding="utf-8")
        app = (WEB / "app.js").read_text(encoding="utf-8")
        self.assertIn('vpath("task/done")', pages)
        self.assertIn("fp: note.fp", pages)
        self.assertIn("boxes.length !== list.length", pages)  # im Leser nur bei eindeutiger Zuordnung
        self.assertIn("window.TBPages.enableTasks(content, n, pagesCtx())", app)

    def test_web_has_ocr_switch_and_image_hits(self):
        js = (WEB / "app.js").read_text(encoding="utf-8")
        self.assertIn("Text in Scans und Bildern erkennen", js)
        self.assertIn("ocr: ocrBox.checked", js)
        self.assertIn("Bild · erkannt", js)
        self.assertIn('" · erkannt"', js)

    def test_web_has_paperless_settings(self):
        html = (WEB / "index.html").read_text(encoding="utf-8")
        refs = re.findall(r'src="([^"]+)"', html)
        self.assertLess(refs.index("/static/paperless.js"), refs.index("/static/app.js"))
        app = (WEB / "app.js").read_text(encoding="utf-8")
        js = (WEB / "paperless.js").read_text(encoding="utf-8")
        self.assertIn('"#/einstellungen/paperless"', app)
        self.assertIn("TBPaperless.settings", app)
        for part in ('"/api/paperless/settings"', '"/api/paperless/token"', '"/api/paperless/check"', "Verbindung prüfen",
                     'type: "password"', "unverschlüsselt"):
            self.assertIn(part, js)


    def test_web_has_paperless_search_and_page(self):
        app = (WEB / "app.js").read_text(encoding="utf-8")
        js = (WEB / "paperless.js").read_text(encoding="utf-8")
        # ⌘K: Paperless erst nach den Notizen, ab 3 Zeichen, nach 300 ms, höchstens 5, eigene Gruppe
        search = app.split("function paperlessHits(q)")[1].split("function chooseHit")[0]
        for part in ("q.trim().length < 3", "}, 300);", "limit=5", '"hit-group"', "Alle ", "Treffer in Paperless",
                     "seq !== search.seq"):
            self.assertIn(part, search)
        on_query = app.split("function onQuery()")[1].split("async function openFile")[0]
        self.assertLess(on_query.index("drawHits(hits);"), on_query.index("paperlessHits(q);"))
        for part in ('"#/paperless"', "TBPaperless.page", '"/api/paperless/inbox/count"', "5 * 60 * 1000",
                     '["paperless", "Paperless"]'):
            self.assertIn(part, app)
        for part in ('"/api/paperless/search?page="', '"/api/paperless/inbox?page="', "Weitere laden", "Nur lesen"):
            self.assertIn(part, js)


    def test_web_has_paperless_doc(self):
        app = (WEB / "app.js").read_text(encoding="utf-8")
        js = (WEB / "paperless.js").read_text(encoding="utf-8")
        for part in ("In Paperless öffnen", "In Vorschau öffnen", "Verweis kopieren", "Ähnliche Dokumente",
                     "Erkannter Text", '"/preview"', '"/open"', '"/similar"', "d.copy_link"):
            self.assertIn(part, js)
        # Verweis in einer Notiz öffnet das Dokument in der App, vor der Behandlung externer Verweise
        click = app.split('$("tb-view").addEventListener("click"')[1]
        self.assertLess(click.index('a.paperless[data-paperless]'), click.index('closest("a.ext")'))


    def test_web_cloud_shapes(self):
        # Form der Wolke: Einstellung, Auswahl in der Leiste, Abruf mit ?shape=, Übergang
        app = (WEB / "app.js").read_text(encoding="utf-8")
        js = (WEB / "overview.js").read_text(encoding="utf-8")
        self.assertIn('"Form der Wolke"', app)
        self.assertIn('["brain", "Gehirn"]', app)
        self.assertIn('shape: "ring" }', app)
        for needle in ('"?shape="', "function drawMorph(", "function nerveLines(", "function topLines(",
                       "d.outline", "d.sat_r", "c.lx != null", "d.name_y"):
            self.assertIn(needle, js)
        hilfe = (WEB / "hilfe.html").read_text(encoding="utf-8")
        self.assertIn('id="m-wolke"', hilfe)
        for word in ("Nebelband", "Gehirn", "Sternbilder"):
            self.assertIn(word, hilfe)

    def test_web_empty_vault_hint(self):
        # Leerer Tresor: deutlicher Hinweis in der Mitte mit Knöpfen, Tafel „Heute“ bleibt weg
        js = (WEB / "overview.js").read_text(encoding="utf-8")
        css = (WEB / "app.css").read_text(encoding="utf-8")
        for needle in ('"Noch keine Notizen"', 'href: "#/erfassen" }, "Erste Notiz erfassen"',
                       'onclick: () => host.reindex() }, "Neu einlesen (⌘R)"',
                       "!(st.data && st.data.nodes.length)"):
            self.assertIn(needle, js)
        rule = css.split(".ov-empty {")[1].split("}")[0]
        self.assertIn("top: 50%", rule)
        self.assertIn(".ov-empty-acts", css)


if __name__ == "__main__":
    unittest.main()
