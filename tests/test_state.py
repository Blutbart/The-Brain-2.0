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


if __name__ == "__main__":
    unittest.main()
