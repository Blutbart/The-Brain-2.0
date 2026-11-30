import json
import os
import sys
import tempfile
import unittest
from pathlib import Path

from tests.helpers import make_vault
from tests.test_store import fts5_available
from thebrain import pdftext

# Ersatz für die Hülle: liest „Seiten“ aus einer Textdatei (Seiten durch \f getrennt)
FAKE = r'''
import json, sys
p = sys.argv[2]
data = open(p, "rb").read()
if data.startswith(b"KAPUTT"):
    print(json.dumps({"error": "PDF nicht lesbar"})); sys.exit(1)
print(json.dumps({"pages": data.decode("utf-8").split("\f")}))
'''


@unittest.skipUnless(fts5_available(), "SQLite ohne FTS5")
class PdfTextTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        base = Path(self.tmp.name)
        self.home = base / "home"
        self.root = make_vault(base / "T", {"a.pdf": "Erste Seite Haus\fZweite Seite Garten", "b/c.pdf": "Nur Dach"})
        helper = base / "helfer.py"
        helper.write_text(FAKE)
        self.calls = []

        def runner(path):
            self.calls.append(Path(path).name)
            return pdftext.run_helper([sys.executable, str(helper)], path)
        self.runner = runner

    def update(self, paths=("a.pdf", "b/c.pdf"), **kw):
        return pdftext.update(self.home, "t", self.root, list(paths), self.runner, **kw)

    def test_pdftext_only_changed(self):
        r = self.update()
        self.assertEqual(sorted(self.calls), ["a.pdf", "c.pdf"])
        self.assertEqual(r["read"], 2)
        hits = pdftext.search(self.home, "t", "garten")
        self.assertEqual([(h["path"], h["page"]) for h in hits], [("a.pdf", 2)])
        self.calls.clear()
        self.update()
        self.assertEqual(self.calls, [])  # unverändert: nicht neu auslesen
        p = self.root / "a.pdf"
        p.write_text("Neu Keller")
        os.utime(p, (1_000_000, 1_000_000))
        self.update()
        self.assertEqual(self.calls, ["a.pdf"])
        self.assertEqual(pdftext.search(self.home, "t", "garten"), [])
        self.assertEqual(len(pdftext.search(self.home, "t", "keller")), 1)

    def test_pdftext_removes_deleted(self):
        self.update()
        self.update(paths=["a.pdf"])
        self.assertEqual(pdftext.search(self.home, "t", "dach"), [])

    def test_pdftext_helper_error_skips(self):
        (self.root / "kaputt.pdf").write_bytes(b"KAPUTT")
        r = self.update(paths=["kaputt.pdf", "a.pdf"])
        self.assertEqual(r["errors"], 1)
        self.assertEqual(len(pdftext.search(self.home, "t", "haus")), 1)
        self.calls.clear()
        self.update(paths=["kaputt.pdf", "a.pdf"])
        self.assertEqual(self.calls, [])  # Fehler gemerkt, nicht bei jedem Lauf wieder

        def boom(path):
            raise OSError("weg")
        pdftext.update(self.home, "t2", self.root, ["a.pdf"], boom)  # kein Abbruch

    def test_pdftext_no_helper_noop(self):
        self.assertEqual(pdftext.default_runner({}), None)
        r = pdftext.update(self.home, "t", self.root, ["a.pdf"], None)
        self.assertEqual(r["read"], 0)
        self.assertFalse((self.home / "pdftext").exists())
        self.assertEqual(pdftext.search(self.home, "t", "haus"), [])

    def test_pdftext_size_limit(self):
        r = self.update(max_bytes=5)
        self.assertEqual(self.calls, [])
        self.assertEqual(r["skipped"], 2)
        many = "\f".join(f"Seite{i}" for i in range(20))
        (self.root / "a.pdf").write_text(many)
        pdftext.update(self.home, "u", self.root, ["a.pdf"], self.runner, max_pages=5)
        self.assertEqual(len(pdftext.search(self.home, "u", "Seite4")), 1)
        self.assertEqual(pdftext.search(self.home, "u", "Seite5"), [])

    def test_search_snippet_marks(self):
        self.update()
        h = pdftext.search(self.home, "t", "haus")[0]
        self.assertIn("\x02Haus\x03", h["snippet"])

    def test_run_helper_parses_and_rejects(self):
        with self.assertRaises(pdftext.PdfError):
            pdftext.run_helper([sys.executable, "-c", "print('kein json')"], "x.pdf")
        with self.assertRaises(pdftext.PdfError):
            pdftext.run_helper([sys.executable, "-c", "import sys; print('{\"pages\": 5}')"], "x.pdf")
