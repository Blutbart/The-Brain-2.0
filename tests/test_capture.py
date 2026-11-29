import base64
import os
import tempfile
import unittest
from datetime import datetime
from pathlib import Path

from tests.helpers import make_vault
from tests.test_store import fts5_available
from thebrain import api, capture, config

PNG = b"\x89PNG\r\n\x1a\n" + b"\x00" * 32
JPG = b"\xff\xd8\xff\xe0" + b"\x00" * 32
NOW = datetime(2026, 1, 2, 3, 4)


class CaptureTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        base = Path(self.tmp.name)
        self.home = base / "home"
        self.root = make_vault(base / "T", {"a.md": "# A"})
        self.v = config.add_vault(self.home, self.root)

    def test_capture_text_file_name_and_frontmatter(self):
        r = capture.capture(self.root, self.v, "# Idee: Garten \"neu\" planen\nmit Beeten", [], NOW)
        self.assertEqual(r["path"], "Posteingang/2026-01-02 0304 Idee Garten neu planen.md")
        text = (self.root / r["path"]).read_text(encoding="utf-8")
        self.assertTrue(text.startswith('---\ntitel: "Idee: Garten \'neu\' planen"\nerstellt: 2026-01-02 03:04\n'
                                        'quelle: schnellerfassung\n---\n'), text)
        self.assertIn("mit Beeten\n", text)

    def test_capture_with_image(self):
        r = capture.capture(self.root, self.v, "", [PNG, JPG], NOW)
        self.assertEqual(r["path"], "Posteingang/2026-01-02 0304 Screenshot.md")
        self.assertEqual(r["images"], ["Posteingang/2026-01-02 0304 Screenshot-bilder/bild-1.png",
                                       "Posteingang/2026-01-02 0304 Screenshot-bilder/bild-2.jpg"])
        self.assertEqual((self.root / r["images"][0]).read_bytes(), PNG)
        text = (self.root / r["path"]).read_text(encoding="utf-8")
        self.assertIn("![Bild 1](<2026-01-02 0304 Screenshot-bilder/bild-1.png>)", text)
        self.assertIn('titel: "Screenshot 02.01.2026 03:04"', text)

    def test_capture_name_collision(self):
        a = capture.capture(self.root, self.v, "Gleich", [], NOW)
        b = capture.capture(self.root, self.v, "Gleich", [PNG], NOW)
        self.assertEqual(a["path"], "Posteingang/2026-01-02 0304 Gleich.md")
        self.assertEqual(b["path"], "Posteingang/2026-01-02 0304 Gleich 2.md")
        self.assertTrue(b["images"][0].startswith("Posteingang/2026-01-02 0304 Gleich 2-bilder/"))

    def test_capture_uses_inbox_setting(self):
        v = config.update_vault(self.home, self.v.id, inbox_dir="00 Eingang/neu")
        r = capture.capture(self.root, v, "x", [], NOW)
        self.assertTrue(r["path"].startswith("00 Eingang/neu/"))

    def test_capture_rejects_empty_and_bad_image(self):
        for text, imgs in (("  ", []), ("x", [b"GIF89a"]), ("x", [b""]), ("x", [PNG] * 21)):
            with self.assertRaises(ValueError):
                capture.capture(self.root, self.v, text, imgs, NOW)
        self.assertFalse((self.root / "Posteingang").exists())


@unittest.skipUnless(fts5_available(), "SQLite ohne FTS5")
class CaptureApiTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        base = Path(self.tmp.name)
        self.home = base / "home"
        self.root = make_vault(base / "T", {"a.md": "# A"})
        self.vid = api.add_vault(self.home, str(self.root), catalog=False)["id"]

    def test_capture_api_and_render(self):
        b64 = base64.b64encode(PNG).decode()
        r = api.capture_note(self.home, self.vid, {"text": "Mit Bild", "images": [b64]}, now=NOW)
        api.reindex(self.home, self.vid, force=True)
        n = api.note_view(self.home, self.vid, r["id"])
        self.assertIn("<img", n["html"])
        self.assertIn("bild-1.png", n["html"])

    def test_capture_api_errors(self):
        for body in ({"text": 5}, {"text": "x", "images": ["***"]}, {"text": "x", "images": "a"}, [], {"text": ""}):
            with self.assertRaises(api.ApiError) as cm:
                api.capture_note(self.home, self.vid, body, now=NOW)
            self.assertEqual(cm.exception.status, 400, body)
