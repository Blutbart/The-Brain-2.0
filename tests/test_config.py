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


class VaultAdminTests(unittest.TestCase):
    def setUp(self):
        import hashlib
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.home = Path(self.tmp.name) / "home"
        self.vault = Path(self.tmp.name) / "Tresor"
        self.vault.mkdir()
        (self.vault / "a.md").write_text("# A", encoding="utf-8")
        (self.vault / "INDEX.md").write_text("x", encoding="utf-8")
        self.v = config.add_vault(self.home, self.vault)
        self.h = lambda: {p.name: hashlib.sha256(p.read_bytes()).hexdigest() for p in self.vault.iterdir()}

    def test_remove_vault_deletes_data_not_folder(self):
        before = self.h()
        data = config.vault_data_dir(self.home, self.v.id)
        (data / "graph.json").write_text("{}", encoding="utf-8")
        removed = config.remove_vault(self.home, self.v.id)
        self.assertEqual(removed.id, self.v.id)
        self.assertEqual(config.load_registry(self.home), [])
        self.assertFalse(data.exists())
        self.assertEqual(self.h(), before)

    def test_remove_unknown_raises(self):
        with self.assertRaises(KeyError) as cm:
            config.remove_vault(self.home, "gibtsnicht")
        self.assertIn("Tresor", str(cm.exception))

    def test_update_exclude_validates(self):
        with self.assertRaises(ValueError):
            config.update_vault(self.home, self.v.id, exclude=["/A/", " ", "/A/", "../x"])
        v = config.update_vault(self.home, self.v.id, exclude=["/A/", " ", "/A/"])
        self.assertEqual(v.exclude, ["/A/"])
        self.assertEqual(config.get_vault(self.home, self.v.id).exclude, ["/A/"])
        with self.assertRaises(ValueError):
            config.validate_exclude(["a\\b"])

    def test_update_cluster_values_validated(self):
        for kw in ({"cluster_depth": 0}, {"cluster_depth": 11}, {"cluster_min_size": 0}, {"cluster_min_size": 1001}):
            with self.assertRaises(ValueError):
                config.update_vault(self.home, self.v.id, **kw)
        v = config.update_vault(self.home, self.v.id, cluster_depth=3, cluster_min_size=5, name="Neu")
        self.assertEqual((v.cluster_depth, v.cluster_min_size, v.name, v.id), (3, 5, "Neu", self.v.id))

    def test_update_vault_cluster_mode(self):
        self.assertEqual(config.get_vault(self.home, self.v.id).cluster_mode, "folder")
        v = config.update_vault(self.home, self.v.id, cluster_mode="tag")
        self.assertEqual(v.cluster_mode, "tag")
        self.assertEqual(config.get_vault(self.home, self.v.id).cluster_mode, "tag")
        v = config.update_vault(self.home, self.v.id, cluster_mode="folder")
        self.assertEqual(v.cluster_mode, "folder")
        for bad in ("link", "", 1, None.__class__):
            with self.assertRaises(ValueError):
                config.update_vault(self.home, self.v.id, cluster_mode=bad)
        self.assertEqual(config.get_vault(self.home, self.v.id).cluster_mode, "folder")

    def test_update_vault_folders_validated(self):
        v = config.update_vault(self.home, self.v.id, inbox_dir="00 Posteingang/", plan_dir="05 Vorplanung",
                                watch=False)
        self.assertEqual((v.inbox_dir, v.plan_dir, v.project_dir, v.watch), ("00 Posteingang", "05 Vorplanung", "Projekte", False))
        self.assertEqual(config.get_vault(self.home, self.v.id).inbox_dir, "00 Posteingang")
        for bad in ("../raus", "/abs", ".geheim", "", 3):
            with self.assertRaises(ValueError, msg=repr(bad)):
                config.update_vault(self.home, self.v.id, project_dir=bad)
        with self.assertRaises(TypeError):
            config.update_vault(self.home, self.v.id, unbekannt="x")
        with self.assertRaises(ValueError):
            config.update_vault(self.home, self.v.id, watch="ja")
        self.assertEqual(config.get_vault(self.home, self.v.id).project_dir, "Projekte")

    def test_old_registry_gets_defaults(self):
        import json
        data = json.loads((self.home / "vaults.json").read_text(encoding="utf-8"))
        for k in ("inbox_dir", "plan_dir", "project_dir", "template_dir", "watch"):
            data["vaults"][0].pop(k)
        (self.home / "vaults.json").write_text(json.dumps(data), encoding="utf-8")
        v = config.get_vault(self.home, self.v.id)
        self.assertEqual((v.inbox_dir, v.plan_dir, v.project_dir, v.template_dir, v.watch),
                         ("Posteingang", "Vorplanung", "Projekte", "Vorlagen", True))

    def test_vault_config_ocr(self):
        import json
        self.assertTrue(config.get_vault(self.home, self.v.id).ocr)
        data = json.loads((self.home / "vaults.json").read_text(encoding="utf-8"))
        data["vaults"][0].pop("ocr")  # ältere Einstellungen ohne das Feld
        (self.home / "vaults.json").write_text(json.dumps(data), encoding="utf-8")
        self.assertTrue(config.get_vault(self.home, self.v.id).ocr)
        self.assertFalse(config.update_vault(self.home, self.v.id, ocr=False).ocr)
        with self.assertRaises(ValueError):
            config.update_vault(self.home, self.v.id, ocr="ja")

    def test_vault_config_new_defaults(self):
        import json
        v = config.get_vault(self.home, self.v.id)
        self.assertEqual((v.review_field, v.daily_dir, v.pdf_search, v.backup, v.backup_keep),
                         ("wiedervorlage", "", True, True, 10))
        data = json.loads((self.home / "vaults.json").read_text(encoding="utf-8"))
        for k in ("review_field", "daily_dir", "pdf_search", "backup", "backup_keep"):
            data["vaults"][0].pop(k)
        (self.home / "vaults.json").write_text(json.dumps(data), encoding="utf-8")
        self.assertEqual(config.get_vault(self.home, self.v.id).backup_keep, 10)
        v = config.update_vault(self.home, self.v.id, review_field="Followup", daily_dir="Tage/",
                                pdf_search=False, backup=False, backup_keep=3)
        self.assertEqual((v.review_field, v.daily_dir, v.pdf_search, v.backup, v.backup_keep),
                         ("followup", "Tage", False, False, 3))
        v = config.update_vault(self.home, self.v.id, daily_dir="")
        self.assertEqual(v.daily_dir, "")
        for bad in ({"backup_keep": 2}, {"backup_keep": 51}, {"review_field": "a b"}, {"review_field": ""},
                    {"pdf_search": "ja"}, {"daily_dir": "../x"}, {"backup": 1}):
            with self.assertRaises(ValueError, msg=bad):
                config.update_vault(self.home, self.v.id, **bad)

    def test_update_catalog_off(self):
        v = config.update_vault(self.home, self.v.id, catalog=False)
        self.assertIsNone(v.catalog_path)
        v = config.update_vault(self.home, self.v.id, catalog=True)
        self.assertEqual(v.catalog_path, "INDEX.md")

    def test_add_vault_catalog_param(self):
        other = Path(self.tmp.name) / "Zwei"
        other.mkdir()
        self.assertIsNone(config.add_vault(self.home, other, catalog=False).catalog_path)

    def test_save_atomic_no_tmp_left(self):
        config.update_vault(self.home, self.v.id, name="X")
        self.assertEqual(sorted(p.name for p in self.home.iterdir() if p.is_file()), ["vaults.json"])
