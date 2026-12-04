"""Hilfe „Sinn, Ziel und Zweck“: eine Quelle (web/hilfe.html + hilfe.css) für App und eigenständige Seite."""
import io
import re
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path

import thebrain
from thebrain import hilfe
from thebrain.__main__ import main

ROOT = Path(__file__).resolve().parent.parent
WEB = ROOT / "thebrain" / "web"


class HilfeTests(unittest.TestCase):
    def setUp(self):
        self.html = (WEB / "hilfe.html").read_text(encoding="utf-8")

    def test_page_structure(self):
        self.assertEqual(self.html.count('<article class="manual"'), 1)
        self.assertIn('<link rel="stylesheet" href="/static/hilfe.css">', self.html)
        refs = re.findall(r'(?:src|href)="(/[^"]*)"', self.html)
        self.assertEqual(refs, ["/static/hilfe.css"])
        self.assertNotIn("<script", self.html)

    def test_toc_anchors_exist(self):
        anchors = re.findall(r'href="#(m-[a-z]+)"', self.html)
        self.assertGreaterEqual(len(set(anchors)), 13)
        ids = set(re.findall(r'id="(m-[a-z]+)"', self.html))
        for a in anchors:
            self.assertIn(a, ids)

    def test_main_topics(self):
        for words in ("Worum es geht", "Ziel", "Grundsätze", "Der Mensch entscheidet, die KI liefert",
                      "Markdown ist die einzige Wahrheit", "Rolle der KI", "Wo deine Daten liegen",
                      "bewusst nicht", "Erste Schritte", "Tastenkürzel", "Begriffe", "Häufige Fragen"):
            self.assertIn(words, self.html)

    def test_areas_and_start_errors_documented(self):
        # 0.10.1: eigene Abschnitte statt nur Listenpunkte
        for part in ('id="m-wissensgebiete"', 'id="m-startfehler"', 'id="m-begriff-wissensgebiet"',
                     "Protokoll kopieren", "xattr -dr com.apple.quarantine", "Neues Wissensgebiet …", "Regel 6a"):
            self.assertIn(part, self.html)

    def test_version_is_current(self):
        major_minor = ".".join(thebrain.__version__.split(".")[:2])
        self.assertIn("Stand: Version " + major_minor, self.html)

    def test_no_personal_data(self):
        for bad in ("AI_OS", "/Users/", "blutbart", "Sven"):
            self.assertNotIn(bad.lower(), self.html.lower())
        self.assertIsNone(re.search(r"[\w.+-]+@[\w-]+\.[\w.]+", self.html))

    def test_css_has_both_themes_and_own_prefix(self):
        css = (WEB / "hilfe.css").read_text(encoding="utf-8")
        self.assertIn(':root[data-theme="dark"]', css)
        self.assertIn(':root:not([data-theme="light"])', css)
        # Nur eigene Namen, damit app.css unberührt bleibt
        for rule in re.findall(r"^([^@/\s}][^{]*)\{", css, flags=re.M):
            for sel in rule.split(","):
                sel = sel.strip()
                if sel.startswith(":root"):
                    continue
                self.assertTrue(sel.startswith(".m-") or sel.startswith(".manual"), sel)
        for var in re.findall(r"^\s*(--[\w-]+):", css, flags=re.M):
            self.assertTrue(var.startswith("--m-"), var)

    def test_standalone_page(self):
        page = hilfe.standalone()
        self.assertNotIn("<link", page)
        self.assertIn("<style>", page)
        self.assertIn('<article class="manual"', page)
        self.assertNotRegex(page, r"https?://(?!www\.w3\.org/2000/svg)")
        with tempfile.TemporaryDirectory() as d:
            out = io.StringIO()
            with redirect_stdout(out):
                self.assertEqual(main(["hilfe", d]), 0)
            target = Path(d) / "The Brain 2.0 Hilfe.html"
            self.assertEqual(target.read_text(encoding="utf-8"), page)
            self.assertIn("Hilfe geschrieben", out.getvalue())

    def test_app_integration(self):
        index = (WEB / "index.html").read_text(encoding="utf-8")
        refs = re.findall(r'(?:src|href)="([^"#][^"]*)"', index)
        self.assertIn("/static/hilfe.css", refs)
        self.assertLess(refs.index("/static/help.js"), refs.index("/static/app.js"))
        self.assertIn('id="tb-help" href="#/hilfe"', index)
        app = (WEB / "app.js").read_text(encoding="utf-8")
        self.assertIn('if (h.startsWith("#/hilfe")) return { view: "help", section:', app)
        self.assertIn('r.view !== "help") { location.replace("#/einrichtung")', app)  # auch ohne Tresor
        self.assertIn("window.TBHelp.page(", app)
        self.assertIn('el("a", { href: "#/hilfe" }', app)  # Hinweis auf der Willkommensseite
        js = (WEB / "help.js").read_text(encoding="utf-8")
        self.assertIn('fetch("/static/hilfe.html"', js)
        self.assertIn("DOMParser", js)
        self.assertIn("preventDefault", js)  # Sprungmarken lösen keine App-Navigation aus

    def test_hilfe_has_second_brain_section(self):
        self.assertIn('id="m-secondbrain"', self.html)
        self.assertIn('href="#m-secondbrain"', self.html)
        for words in ("Was ist ein Second Brain?", "Was es ist", "Wozu", "Wie es funktioniert", "Vorteile",
                      "Was es nicht ist", "Erfassen", "Einsortieren", "Verdichten", "Nutzen"):
            self.assertIn(words, self.html)

    def test_hilfe_has_prompt_section(self):
        self.assertIn('id="m-prompt"', self.html)
        self.assertIn('id="m-einrichtung"', self.html)
        for words in ("Vom Gedanken zum Prompt", "Profile", "Quellen aus dem Tresor", "Mit Claude schärfen",
                      "Projektordner", "Ein kurzes Beispiel", "Der Einrichtungs-Prompt", "keine Notiztexte"):
            self.assertIn(words, self.html)

    def test_hilfe_glossary_anchors(self):
        ids = set(re.findall(r'id="(m-[a-z-]+)"', self.html))
        for a in re.findall(r'href="#(m-[a-z-]+)"', self.html):
            self.assertIn(a, ids)
        for term in ("tresor", "wikilink", "rueckverweis", "bereich", "posteingang", "wikiseite", "quelle", "prompt",
                     "claudecode", "lauf", "sicherung"):
            self.assertIn(f'id="m-begriff-{term}"', self.html)
            self.assertIn(f'href="#m-begriff-{term}"', self.html)
        # Sprungziele aus der App (K6): #/hilfe/<abschnitt>
        js = (WEB / "help.js").read_text(encoding="utf-8")
        self.assertIn('"einrichtungs-prompt": "einrichtung"', js)
        self.assertIn("vorplanung: \"prompt\"", js)
        for target in ("m-loeschen", "m-einrichtung", "m-prompt"):
            self.assertIn(f'id="{target}"', self.html)
        self.assertIn("#/hilfe/vorplanung", (WEB / "planner.js").read_text(encoding="utf-8"))

    def test_hilfe_mentions_trash_rule(self):
        rule = "Die App löscht nur, was du in der Löschliste bestätigst, und nur in den Papierkorb. Vorher legt sie eine Sicherung an."
        self.assertGreaterEqual(self.html.count(rule), 2)  # Grundsatz 3 und Karte „Nicht endgültig löschen“
        self.assertNotIn("Gelöscht wird nie etwas", self.html)
        self.assertNotIn("Die App löscht weder Notizen", self.html)
        self.assertIn("<kbd>⌥⌘⌫</kbd>", self.html)

    def test_shell_help_menu(self):
        swift = (ROOT / "mac" / "Sources" / "main.swift").read_text(encoding="utf-8")
        self.assertIn('submenu("Hilfe"', swift)
        self.assertIn('item("\\(appName) Hilfe", #selector(openHelp), "?")', swift)
        self.assertIn("NSApp.helpMenu = helpMenu.submenu", swift)
        self.assertIn("js(\"location.hash = '#/hilfe'\")", swift)


if __name__ == "__main__":
    unittest.main()
