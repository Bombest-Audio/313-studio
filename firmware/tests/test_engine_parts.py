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
API_NAMES = ("beat", "sounds", "pads", "knobs", "motion", "hand", "screen", "midi", "addons")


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


class MergeTests(unittest.TestCase):
    def setUp(self):
        self.target = view.blank()
        self.target.update({"chip": ["HOME", view.PLAIN], "status": "P1  120BPM", "shift": True, "hook": False,
                            "transport": "play", "big": "KICK", "bigStyle": "plain", "bar": 0.0, "glitch": False,
                            "lines": ["A", "B", "C", "D"], "map": "O" * 16, "strip": [1] * 16, "sheet": True})

    def test_everything_sent_gives_the_target(self):
        sent = view.areas(None, self.target)
        self.assertEqual(view.merge(None, self.target, sent), self.target)

    def test_only_the_sent_areas_change(self):
        sent = [(0, "chip", 1.0), (2, "map.3", 1.0), (2, "strip.5", 1.0), (4, "line.2", 1.0)]
        shown = view.merge(None, self.target, sent)
        blank = view.blank()
        self.assertEqual(shown["chip"], self.target["chip"])
        self.assertEqual(shown["map"], "   O" + " " * 12)
        self.assertEqual(shown["strip"], [None] * 5 + [1] + [None] * 10)
        self.assertEqual(shown["lines"], ["", "", "C", ""])
        for key in ("status", "transport", "big", "shift", "sheet"):
            self.assertEqual(shown[key], blank[key])

    def test_what_is_left_is_planned_next(self):
        now, later = view.plan(None, self.target, budget=3)
        shown = view.merge(None, self.target, now, sheet_done=False)
        self.assertEqual(sorted(a[1] for a in view.areas(shown, self.target)), sorted(a[1] for a in later))

    def test_a_wiping_sheet_is_not_recorded_yet(self):
        sent = [(3, "sheet", 1.0)]
        self.assertFalse(view.merge(None, self.target, sent, sheet_done=False)["sheet"])
        self.assertTrue(view.merge(None, self.target, sent, sheet_done=True)["sheet"])

    def test_old_is_not_changed(self):
        old = view.blank()
        view.merge(old, self.target, view.areas(None, self.target))
        self.assertEqual(old, view.blank())


if __name__ == "__main__":
    unittest.main()
