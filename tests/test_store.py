import sqlite3
import tempfile
import unittest
from pathlib import Path

from thebrain.note import parse_note
from thebrain.store import build_store, search


def fts5_available():
    try:
        c = sqlite3.connect(":memory:")
        c.execute("CREATE VIRTUAL TABLE t USING fts5(x)")
        return True
    except sqlite3.Error:
        return False


def N(path, text):
    return parse_note(path, text.encode("utf-8"), ["titel"], ["tags"])


@unittest.skipUnless(fts5_available(), "SQLite ohne FTS5: Suchdatenbank kann nicht getestet werden")
class StoreTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.db = Path(self.tmp.name) / "index.sqlite"

    def build(self, notes):
        build_store(self.db, notes, {n.id: "" for n in notes})

    def test_search_finds_by_title_ranked_first(self):
        self.build([N("a.md", "---\ntitel: Anderes\n---\nGarten Garten Garten Text"),
                    N("b.md", "---\ntitel: Garten\n---\nirgendwas")])
        res = search(self.db, "Garten")
        self.assertEqual([r["id"] for r in res], ["b", "a"])
        self.assertEqual(set(res[0]), {"id", "title", "snippet"})

    def test_search_umlaut_and_prefix(self):
        self.build([N("a.md", "# Große Idee\ntext"), N("b.md", "# Über Fahrräder\nx")])
        self.assertEqual([r["id"] for r in search(self.db, "Große")], ["a"])
        self.assertEqual([r["id"] for r in search(self.db, "grosse")], [])
        self.assertEqual([r["id"] for r in search(self.db, "über")], ["b"])
        self.assertEqual([r["id"] for r in search(self.db, "uber")], ["b"])
        self.assertEqual([r["id"] for r in search(self.db, "gro")], ["a"])

    def test_search_special_chars_no_error(self):
        self.build([N("a.md", "# A\ntext")])
        for q in ['"(*', "", "   ", "AND OR NOT", "a-b", "'; DROP TABLE notes;--"]:
            self.assertIsInstance(search(self.db, q), list)
        self.assertEqual(search(self.db, '"(*'), [])

    def test_rebuild_replaces_old(self):
        self.build([N("a.md", "# Alt\nfoo")])
        self.build([N("b.md", "# Neu\nbar")])
        self.assertEqual(search(self.db, "foo"), [])
        self.assertEqual(len(search(self.db, "bar")), 1)
        self.assertFalse(self.db.with_suffix(".tmp").exists())

    def test_limit(self):
        self.build([N(f"n{i}.md", "# T\ngemeinsam") for i in range(5)])
        self.assertEqual(len(search(self.db, "gemeinsam", limit=3)), 3)


if __name__ == "__main__":
    unittest.main()
