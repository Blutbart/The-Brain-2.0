import hashlib
import os
import subprocess
import sys
import tempfile
import unicodedata
import unittest
from pathlib import Path

from tests.helpers import make_vault
from thebrain.config import add_vault, vault_data_dir
from thebrain.indexer import run_index

REPO = Path(__file__).resolve().parent.parent

FILES = {
    "Start.md": "---\ntitel: Start\ntags: [a]\n---\nSiehe [[Über Größe]] und [[index]] [[fehlt]]",
    unicodedata.normalize("NFD", "Über Größe.md"): "# Über Größe\nZurück zu [[Start]] #idee",
    "eins/index.md": "# Index eins\n[[Start]]",
    "zwei/index.md": "# Index zwei\nnichts",
    "zwei/kaputt.md": "---\ntitel: offen\nkein ende\n# Überschrift\n",
    "leer.md": "",
    "latin.md": b"# Gr\xfc\xdfe\n[[Start]]",
    ".git/intern.md": "# darf nicht erscheinen",
}


def hash_tree(root: Path, skip=()):
    out = {}
    for p in sorted(root.rglob("*")):
        if p.is_file() and p.relative_to(root).as_posix() not in skip:
            out[p.relative_to(root).as_posix()] = hashlib.sha256(p.read_bytes()).hexdigest()
    return out


class IndexerTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        base = Path(self.tmp.name)
        self.home = base / "home"
        self.root = make_vault(base / "Testtresor", FILES)
        self.vault = add_vault(self.home, self.root)

    def test_end_to_end_two_runs_identical(self):
        r1 = run_index(self.home, self.vault.id)
        g1 = (vault_data_dir(self.home, self.vault.id) / "graph.json").read_bytes()
        i1 = (self.root / "INDEX.md").read_bytes()
        r2 = run_index(self.home, self.vault.id)
        g2 = (vault_data_dir(self.home, self.vault.id) / "graph.json").read_bytes()
        i2 = (self.root / "INDEX.md").read_bytes()
        self.assertEqual(g1, g2)
        self.assertEqual(i1, i2)
        self.assertEqual(r1.catalog, "geschrieben")
        self.assertEqual(r2.catalog, "unveraendert")
        self.assertEqual(r1.notes, 7)
        self.assertEqual(r1.broken, 1)
        self.assertEqual(r1.ambiguous, 1)
        self.assertTrue(any("kaputt" in w and "Kopfbereich" in w for w in r1.warnings))
        self.assertTrue(any("latin" in w and "UTF-8" in w for w in r1.warnings))
        self.assertNotIn(b"intern", g1)
        self.assertIn("Über Größe".encode("utf-8"), g1)

    def test_vault_files_untouched(self):
        before = hash_tree(self.root)
        run_index(self.home, self.vault.id)
        after = hash_tree(self.root)
        self.assertEqual(set(after) - set(before), {"INDEX.md"})
        self.assertEqual({k: v for k, v in after.items() if k != "INDEX.md"}, before)
        self.assertEqual(sorted(os.listdir(self.root)), sorted(set(os.listdir(self.root))))
        self.assertFalse(any(n.endswith(".tmp") for n in os.listdir(self.root)))

    def test_data_not_in_vault(self):
        run_index(self.home, self.vault.id)
        self.assertFalse((self.root / "graph.json").exists())
        self.assertFalse((self.root / "index.sqlite").exists())

    def test_catalog_conflict_reported_not_fatal(self):
        (self.root / "INDEX.md").write_text("# Mein Index\n", encoding="utf-8")
        r = run_index(self.home, self.vault.id)
        self.assertTrue(r.catalog.startswith("Konflikt"))
        self.assertEqual((self.root / "INDEX.md").read_text(encoding="utf-8"), "# Mein Index\n")
        self.assertTrue((vault_data_dir(self.home, self.vault.id) / "graph.json").exists())
        self.assertEqual(r.notes, 7)

    def cli(self, *args):
        env = dict(os.environ, THEBRAIN_HOME=str(self.home))
        return subprocess.run([sys.executable, "-m", "thebrain", *args], cwd=REPO, env=env,
                              capture_output=True, text=True, encoding="utf-8")

    def test_cli_index_and_search(self):
        r = self.cli("index", self.vault.id)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("7 Notizen", r.stdout)
        s = self.cli("search", self.vault.id, "grösse")
        self.assertEqual(s.returncode, 0, s.stderr)
        s = self.cli("search", self.vault.id, "über")
        self.assertIn("Über Größe", s.stdout)
        self.assertEqual(self.cli("index", "gibtsnicht").returncode, 1)
        lst = self.cli("vault", "list")
        self.assertIn(self.vault.id, lst.stdout)

    def test_cli_add_and_conflict_exit_code(self):
        other = make_vault(Path(self.tmp.name) / "Zweiter", {"a.md": "# A", "INDEX.md": "# fremd"})
        a = self.cli("vault", "add", str(other), "--name", "Zweiter")
        self.assertEqual(a.returncode, 0, a.stderr)
        self.assertEqual(self.cli("index", "zweiter").returncode, 2)
        self.assertEqual(self.cli("vault", "add", str(other)).returncode, 1)


if __name__ == "__main__":
    unittest.main()
