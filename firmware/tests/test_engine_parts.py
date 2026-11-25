"""The pieces the engine is built from: settings, undo, and what the screen holds after a partial send.
Run from the repo root: python3 -m unittest discover -s firmware/tests -v"""
import os
import pathlib
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from boxcase import BoxCase  # noqa: E402
import box  # noqa: E402
from box import view  # noqa: E402
from box.undo import Undo  # noqa: E402

BOX_DIR = pathlib.Path(box.__file__).resolve().parent
API_NAMES = ("beat", "sounds", "pads", "knobs", "motion", "hand", "screen", "midi", "addons", "effects")


class ModuleNames(unittest.TestCase):
    def test_no_module_hides_a_box_api_name(self):
        """Importing box/knobs.py would replace box.knobs, the object teams use, with the module."""
        modules = set(p.stem for p in BOX_DIR.glob("*.py"))
        self.assertEqual(sorted(modules & set(API_NAMES)), [])


class FakeBeat:
    def __init__(self):
        self.state = "a"

    def snapshot(self):
        return self.state

    def restore(self, snap):
        self.state = snap


class UndoTests(unittest.TestCase):
    def test_empty_slot_does_nothing(self):
        beat = FakeBeat()
        self.assertIsNone(Undo(beat).swap())
        self.assertEqual(beat.state, "a")

    def test_undo_then_redo(self):
        beat = FakeBeat()
        undo = Undo(beat)
        undo.remember(beat.snapshot())
        beat.state = "b"
        self.assertEqual(undo.swap(), "UNDO")
        self.assertEqual(beat.state, "a")
        self.assertEqual(undo.swap(), "REDO")
        self.assertEqual(beat.state, "b")
        self.assertEqual(undo.swap(), "UNDO")

    def test_a_new_change_makes_the_next_press_an_undo(self):
        beat = FakeBeat()
        undo = Undo(beat)
        undo.remember("a")
        undo.swap()
        undo.remember("c")
        self.assertEqual(undo.swap(), "UNDO")
        self.assertEqual(beat.state, "c")


class SettingsTests(BoxCase):
    def test_get_reads_the_beat_and_the_project(self):
        s = self.engine.settings
        self.assertEqual(s.get("beat.tempo"), self.engine.beat.tempo)
        self.assertEqual(s.get("volume"), self.engine.project["volume"])
        self.assertIsNone(s.get("sounds.nope.pitch"))
        self.assertIsNone(s.get("name"))                    # not a number

    def test_apply_clamps_swing(self):
        self.engine.settings.apply("beat.swing", 5)
        self.assertEqual(self.engine.beat.swing, box.project.SWING_MAX)

    def test_apply_none_changes_nothing(self):
        before = self.engine.snapshot()
        self.engine.settings.apply("none", 1)
        self.assertEqual(self.engine.snapshot(), before)

    def test_set_tells_the_hardware_about_volume(self):
        self.assertIsNone(self.engine.settings.set("volume", 0.25))
        self.assertEqual(self.engine.project["volume"], 0.25)
        self.assertEqual(self.engine.hw.volume, 0.25)

    def test_set_reports_a_missing_setting(self):
        self.assertIn("no such setting", self.engine.settings.set("nope.thing", 1))

    def test_set_a_pattern_row(self):
        sound = list(self.engine.project["sounds"])[0]
        self.assertIsNone(self.engine.settings.set("beat.patterns.0.%s" % sound, "x" * 16))
        self.assertEqual(self.engine.beat.patterns[0][sound], "x" * 16)
        self.assertIn("no sound called", self.engine.settings.set("beat.patterns.0.nope", "x"))


if __name__ == "__main__":
    unittest.main()
