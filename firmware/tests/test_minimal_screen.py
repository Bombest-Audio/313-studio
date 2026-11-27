"""The minimal screens on the pretend box, end to end: what the engine puts in the View after real presses and turns.
docs/box-ux.md B6 to B8, and the Review Focus list in docs/superpowers/plans/2026-11-17-minimal-ui.md."""
import json
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from boxcase import ROOT, BoxCase, knob_test_project  # noqa: E402
from sim.simbox import SimBox  # noqa: E402
from box import view  # noqa: E402

QUIET = ("SHIFT ON", "SHIFT OFF", "LIVE ON", "LIVE OFF")


class EngineScreenTests(BoxCase):
    PROJECT = knob_test_project()             # a kick with fixed numbers (boxcase.py)
    def shown(self):
        self.box.run(0.11)                      # the screen is drawn 10 times a second
        return self.box.display.snapshot()["view"]

    def chord(self, first, second):
        self.hw.press_key(first)
        self.box.run(0.04)
        self.hw.press_key(second)
        self.box.run(0.04)
        self.hw.release_key(first)
        self.hw.release_key(second)

    def test_soft_chord_shows_on_next_refresh(self):
        self.chord("SOUND", "PATTERN")
        self.box.run(0.2)                       # past the 100 ms the chord keys wait (softshoulders.py)
        v = self.shown()
        self.assertTrue(v["marks"]["shift"])
        self.assertEqual(self.engine.toasts.current(self.box.now_ms())[0], "SHIFT ON")
        self.assertIsNone(v["take"])            # the toast stays off the screen: the S mark says it
        self.chord("SOUND", "PATTERN")
        self.box.run(0.2)
        self.assertFalse(self.shown()["marks"]["shift"])
        self.chord("STEP", "MUTE")
        self.box.run(0.2)
        v = self.shown()
        self.assertEqual(v["label"], ["LIVE", "plain"])
        self.chord("STEP", "MUTE")
        self.box.run(0.2)
        v = self.shown()
        self.assertEqual(v["label"], ["", "plain"])
        for text in QUIET:
            self.assertNotIn(text, json.dumps(v))

    def test_tap_reply_is_note_not_takeover(self):
        self.key("MUTE")
        self.pad(0)
        v = self.shown()
        self.assertEqual(v["note"], "OFF")
        self.assertIsNone(v["take"])
        self.assertEqual(v["label"], ["MUTE", "inv"])
        self.box.run(1.1)
        self.assertEqual(self.shown()["note"], "")

    def test_pattern_replies_are_notes(self):
        self.key("PATTERN")
        count = len(self.engine.beat.patterns)
        self.pad(count)                         # the plus pad
        self.assertEqual(self.shown()["note"], "NEW P%d" % (count + 1))
        self.pad(15)                            # past the plus: refused
        self.assertEqual(self.shown()["note"], "NO P16")

    def test_knob_takeover_expires_after_1s(self):
        self.turn(1, 0.22)
        self.turn(1, 0.6)
        self.assertEqual(self.shown()["take"]["label"], "DECAY")
        self.box.run(0.7)
        self.assertIsNotNone(self.shown()["take"])
        self.box.run(0.5)
        self.assertIsNone(self.shown()["take"])

    def test_mode_key_ends_a_knob_takeover(self):
        self.turn(1, 0.22)
        self.turn(1, 0.6)
        self.key("STEP")
        v = self.shown()
        self.assertIsNone(v["take"])
        self.assertEqual(v["label"], ["STEP", "inv"])

    def test_error_replaces_the_knob_and_the_knob_does_not_come_back(self):
        self.turn(1, 0.22)
        self.turn(1, 0.6)
        self.engine._error("ERR L12")
        v = self.shown()
        self.assertEqual((v["take"]["value"], v["take"]["style"]), ("ERR L12", "inv"))
        self.box.run(2.6)
        self.assertIsNone(self.shown()["take"])

    def test_a_failing_midi_send_does_not_pin_the_knob_takeover(self):
        self.box.send(**{"set": "midi.enabled", "v": True})

        def broken(status, note, velocity, channel):
            raise OSError("USB MIDI write failed")
        self.hw.midi_send = broken
        self.turn(1, 0.22)
        self.turn(1, 0.6)
        self.assertIsNotNone(self.shown()["take"])
        self.box.run(2.0)
        self.assertIsNone(self.shown()["take"])

    def test_the_beat_plays_with_no_screen(self):
        """A loose screen must not stop the beat: with no display at all, steps and pad presses still work."""
        self.engine.display = None
        self.key("PLAY")
        self.box.run(0.6)
        self.pad(0)
        self.box.run(0.2)
        self.assertTrue(self.engine.beat.playing)

    def test_uncaught_knob_shows_its_arrow(self):
        self.turn(1, 0.95)                      # far above decay's 350 ms: not caught
        take = self.shown()["take"]
        self.assertEqual(take["label"], "DECAY")
        self.assertEqual(take["arrow"], "<")

    def test_hit_shows_solid_while_playing(self):
        self.key("PLAY")
        hits = []
        for _ in range(20):
            self.box.run(0.03)
            v = self.box.display.snapshot()["view"]
            hits.append("S" in v["grid"])
            self.assertTrue(any(f & view.HEAD for f in v["row"]))
        self.assertTrue(any(hits))


class OldProjectTests(unittest.TestCase):
    def test_old_play_view_values_still_load(self):
        with open(os.path.join(ROOT, "CIRCUITPY", "project.json")) as f:
            project = json.load(f)
        for value in ("bpm", "message", "sound", "grid"):
            project["screen"]["play_view"] = value
            box = SimBox(project_text=json.dumps(project))
            try:
                box.run(1.7)
                v = box.display.snapshot()["view"]
                self.assertEqual(v["label"], ["", "plain"], value)
                self.assertIsNone(v["take"], value)
                self.assertEqual(box.engine.project["screen"]["play_view"], value)
            finally:
                box.close()


if __name__ == "__main__":
    unittest.main()
