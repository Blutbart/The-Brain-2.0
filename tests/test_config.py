import os
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from thebrain import config


class ConfigTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.home = Path(self.tmp.name) / "home"
        self.home.mkdir()
        self.vault = Path(self.tmp.name) / "Mein Tresor"
        self.vault.mkdir()

    def test_add_and_load_roundtrip(self):
        v = config.add_vault(self.home, self.vault)
        self.assertEqual(v.name, "Mein Tresor")
        self.assertEqual(v.id, "mein-tresor")
        self.assertEqual(v.exclude, list(config.DEFAULT_EXCLUDE))
        loaded = config.load_registry(self.home)
        self.assertEqual(loaded, [v])
        self.assertEqual(config.get_vault(self.home, v.id), v)

    def test_load_registry_missing_is_empty(self):
        self.assertEqual(config.load_registry(self.home), [])

    def test_slugify_umlaute(self):
        self.assertEqual(config.slugify("Second Brain privat"), "second-brain-privat")
        self.assertEqual(config.slugify("Größe Ü"), "groesse-ue")

    def test_add_vault_duplicate_path_raises(self):
        config.add_vault(self.home, self.vault)
        with self.assertRaises(ValueError):
            config.add_vault(self.home, self.vault, name="Anders")

    def test_add_vault_duplicate_id_raises(self):
        other = Path(self.tmp.name) / "zweiter"
        other.mkdir()
        config.add_vault(self.home, self.vault, name="Test")
        with self.assertRaises(ValueError):
            config.add_vault(self.home, other, name="Test")

    def test_add_vault_missing_folder_raises(self):
        with self.assertRaises(ValueError):
            config.add_vault(self.home, Path(self.tmp.name) / "gibtsnicht")

    def test_get_vault_unknown_raises_german(self):
        with self.assertRaises(KeyError) as cm:
            config.get_vault(self.home, "x")
        self.assertIn("Tresor", str(cm.exception))

    def test_app_home_env_override(self):
        with mock.patch.dict(os.environ, {"THEBRAIN_HOME": str(self.home)}):
            self.assertEqual(config.app_home(), self.home)

    def test_vault_data_dir_created(self):
        d = config.vault_data_dir(self.home, "abc")
        self.assertTrue(d.is_dir())
        self.assertEqual(d, self.home / "vaults" / "abc")


if __name__ == "__main__":
    unittest.main()


class NfdNameTests(unittest.TestCase):
    def test_slugify_nfd_input(self):
        import unicodedata
        self.assertEqual(config.slugify(unicodedata.normalize("NFD", "Größe Ü")), "groesse-ue")

    def test_add_vault_nfd_folder_name_is_nfc(self):
        import unicodedata
        with tempfile.TemporaryDirectory() as t:
            folder = Path(t) / unicodedata.normalize("NFD", "Größe")
            folder.mkdir()
            v = config.add_vault(Path(t) / "home", folder)
            self.assertEqual(v.id, "groesse")
            self.assertEqual(v.name, "Größe")


class ClusterFieldTests(unittest.TestCase):
    def test_old_registry_without_cluster_fields_loads(self):
        import json
        with tempfile.TemporaryDirectory() as t:
            home = Path(t)
            (home / "vaults.json").write_text(json.dumps({"vaults": [{"id": "a", "name": "A", "path": "/x"}]}),
                                              encoding="utf-8")
            v = config.load_registry(home)[0]
            self.assertEqual((v.cluster_depth, v.cluster_min_size), (2, 3))
