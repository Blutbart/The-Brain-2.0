import os
import tempfile
import unittest
from pathlib import Path

from thebrain import vaultwrite as vw


class VaultWriteTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.base = Path(self.tmp.name)
        self.root = self.base / "Tresor"
        self.root.mkdir()

    def test_check_rel_rejects_bad(self):
        for bad in ["", "/abs.md", "a/../b.md", "..", "a//b.md", "a\\b.md", ".git/x.md", "a/.obsidian/x",
                    "a\x00b", "x/ y.md", "./a.md", 5]:
            with self.assertRaises(ValueError, msg=repr(bad)):
                vw.check_rel(bad)
        self.assertEqual(vw.check_rel("Projekte/.claude/skills/x/SKILL.md"), "Projekte/.claude/skills/x/SKILL.md")
        self.assertEqual(vw.check_rel("Ü̈ber.md".replace("Ü̈", "Ü")), "Über.md")

    def test_check_folder_strips_trailing_slash(self):
        self.assertEqual(vw.check_folder("00 Posteingang/"), "00 Posteingang")

    def test_create_file_new_and_nested(self):
        p = vw.create_file(self.root, "A/B/neu.md", b"hallo")
        self.assertEqual(p.read_bytes(), b"hallo")
        self.assertEqual(sorted(os.listdir(self.root / "A" / "B")), ["neu.md"])  # keine Temp-Reste

    def test_create_file_never_overwrites(self):
        (self.root / "da.md").write_text("alt", encoding="utf-8")
        with self.assertRaises(FileExistsError):
            vw.create_file(self.root, "da.md", b"neu")
        self.assertEqual((self.root / "da.md").read_text(encoding="utf-8"), "alt")
        self.assertEqual(sorted(os.listdir(self.root)), ["da.md"])

    def test_create_rejects_symlink_dir(self):
        outside = self.base / "draussen"
        outside.mkdir()
        (self.root / "link").symlink_to(outside, target_is_directory=True)
        with self.assertRaises(ValueError):
            vw.create_file(self.root, "link/x.md", b"x")
        self.assertEqual(list(outside.iterdir()), [])

    def test_create_rejects_symlink_file(self):
        outside = self.base / "ziel.md"
        outside.write_text("x", encoding="utf-8")
        (self.root / "l.md").symlink_to(outside)
        with self.assertRaises((ValueError, FileExistsError)):
            vw.create_file(self.root, "l.md", b"neu")
        self.assertEqual(outside.read_text(encoding="utf-8"), "x")

    def test_replace_requires_same_fingerprint(self):
        p = vw.create_file(self.root, "Plan.md", b"eins")
        fp = vw.fingerprint(p)
        fp2 = vw.replace_file(self.root, "Plan.md", b"zwei", fp)
        self.assertEqual(p.read_bytes(), b"zwei")
        self.assertNotEqual(fp, fp2)
        with self.assertRaises(vw.WriteConflict):
            vw.replace_file(self.root, "Plan.md", b"drei", fp)  # alter Fingerabdruck
        p.write_bytes(b"von aussen")
        with self.assertRaises(vw.WriteConflict):
            vw.replace_file(self.root, "Plan.md", b"vier", fp2)
        self.assertEqual(p.read_bytes(), b"von aussen")
        with self.assertRaises(vw.WriteConflict):
            vw.replace_file(self.root, "fehlt.md", b"x", "0-0-0")

    def test_unique_name_counts_up(self):
        self.assertEqual(vw.unique_name(self.root, "Ein", "Notiz", ".md"), "Ein/Notiz.md")
        (self.root / "Ein").mkdir()
        (self.root / "Ein" / "notiz.md").write_text("x", encoding="utf-8")
        (self.root / "Ein" / "Notiz 2.md").write_text("x", encoding="utf-8")
        self.assertEqual(vw.unique_name(self.root, "Ein", "Notiz", ".md"), "Ein/Notiz 3.md")
        self.assertEqual(vw.unique_name(self.root, "", "Wurzel", ".md"), "Wurzel.md")

    def test_make_dirs(self):
        p = vw.make_dirs(self.root, "Wissen/wiki")
        self.assertTrue(p.is_dir())
        vw.make_dirs(self.root, "Wissen/wiki")  # zweimal ist kein Fehler
        (self.root / "datei").write_text("x", encoding="utf-8")
        with self.assertRaises(ValueError):
            vw.make_dirs(self.root, "datei")

    def test_safe_stem(self):
        self.assertEqual(vw.safe_stem("  Was: tun? [[x]] #tag / a\\b  "), "Was tun x tag a b")
        self.assertEqual(vw.safe_stem("..."), "Ohne Titel")
        self.assertLessEqual(len(vw.safe_stem("wort " * 50)), 80)


if __name__ == "__main__":
    unittest.main()
