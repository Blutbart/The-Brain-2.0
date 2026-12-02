"""Stufe 8a: Darstellung (Sterne, Sternschnuppe) und Löschvormerkung in ui-state.json."""
import tempfile
import unittest
from pathlib import Path

from thebrain import config, state


class AppearanceStarsTests(unittest.TestCase):
    def test_appearance_stars_default(self):
        with tempfile.TemporaryDirectory() as t:
            home = Path(t)
            self.assertEqual(state.load_state(home)["appearance"]["stars"], "normal")
            for v in ("few", "normal", "many"):
                self.assertEqual(state.save_state(home, {"appearance": {"stars": v}})["appearance"]["stars"], v)
            for bad in ("viele", 3, None, ""):
                self.assertEqual(state.save_state(home, {"appearance": {"stars": bad}})["appearance"]["stars"], "normal")

    def test_appearance_shooting_bool(self):
        with tempfile.TemporaryDirectory() as t:
            home = Path(t)
            self.assertIs(state.load_state(home)["appearance"]["shooting"], True)
            self.assertIs(state.save_state(home, {"appearance": {"shooting": False}})["appearance"]["shooting"], False)
            for bad in ("nein", 0, None):
                self.assertIs(state.save_state(home, {"appearance": {"shooting": bad}})["appearance"]["shooting"], True)


class TrashMarkTests(unittest.TestCase):
    def _home(self, t):
        home = Path(t) / "home"
        root = Path(t) / "T"
        root.mkdir()
        return home, config.add_vault(home, root).id

    def test_trash_marks_clean_like_favorites(self):
        with tempfile.TemporaryDirectory() as t:
            home, vid = self._home(t)
            self.assertEqual(state.load_state(home)["trash_marks"], {})
            s = state.save_state(home, {"trash_marks": {vid: ["a.md", "a.md", 3, "b.md", ""]}})
            self.assertEqual(s["trash_marks"], {vid: ["a.md", "b.md"]})
            self.assertEqual(state.load_state(home)["trash_marks"], {vid: ["a.md", "b.md"]})
            self.assertEqual(state.save_state(home, {"trash_marks": "kaputt"})["trash_marks"], {})

    def test_trash_marks_unknown_vault_dropped(self):
        with tempfile.TemporaryDirectory() as t:
            home, vid = self._home(t)
            s = state.save_state(home, {"trash_marks": {vid: ["a.md"], "weg": ["x.md"], 5: ["y.md"]}})
            self.assertEqual(s["trash_marks"], {vid: ["a.md"]})

    def test_trash_marks_limit(self):
        with tempfile.TemporaryDirectory() as t:
            home, vid = self._home(t)
            s = state.save_state(home, {"trash_marks": {vid: [f"n{i}.md" for i in range(900)]}})
            self.assertEqual(len(s["trash_marks"][vid]), state.MAX_TRASH_MARKS)
            self.assertEqual(state.MAX_TRASH_MARKS, 500)

    def test_unmark_helper(self):
        with tempfile.TemporaryDirectory() as t:
            home, vid = self._home(t)
            state.save_state(home, {"trash_marks": {vid: ["a.md", "b.md", "c.md"]}, "favorites": {vid: ["a.md"]}})
            s = state.unmark_trash(home, vid, ["a.md", "c.md", "x.md"])
            self.assertEqual(s["trash_marks"][vid], ["b.md"])
            self.assertEqual(s["favorites"][vid], ["a.md"])  # Favoriten bleiben unberührt


if __name__ == "__main__":
    unittest.main()
