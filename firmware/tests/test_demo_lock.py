"""Demo lock: engine edits off, team code on (docs/box-ux.md A6). Pads and PLAY work; nothing else changes the box,
but every hook still runs. Run from the repo root: python3 -m unittest discover -s firmware/tests -v"""
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from boxcase import BoxCase, knob_test_project  # noqa: E402
from box import keymodel  # noqa: E402

HOOKS = """import box

keys = []
pads = []
events = []


@box.on_key
def k(name):
    keys.append(name)


@box.on_pad
def p(n):
    pads.append(n)


@box.on_release
def r(n):
    events.append(("release", n))


@box.on_swipe("left")
def swipe_left():
    events.append("swipe")
"""


def team():
    return sys.modules["my_box"]


class LockedBoxTests(BoxCase):
    def setUp(self):
        super().setUp()
        self.lock(True)

    def test_mode_keys_do_nothing(self):
        for key in ("SOUND", "PATTERN", "TEMPO", "STEP", "MUTE"):
            with self.subTest(key=key):
                self.key(key)
                self.assertIsNone(self.c.mode)

    def test_shift_and_its_jobs_do_nothing(self):
        self.engine.beat.set_step("kick", 3)
        self.down("SHIFT")
        self.assertFalse(self.c.shift)
        self.key("STEP")
        self.assertTrue(self.engine.beat.is_on("kick", 3))
        self.pad(1)
        self.assertEqual(self.c.selected_pad, 0)
        self.up("SHIFT")

    def test_shift_play_does_not_save(self):
        before = self.box.read_disk("project.json")
        self.engine.beat.tempo = 99
        self.down("SHIFT")
        self.hw.press_key("PLAY")
        self.box.run(0.7)
        self.hw.release_key("PLAY")
        self.up("SHIFT")
        self.assertEqual(self.box.read_disk("project.json"), before)

    def test_play_still_starts_the_beat(self):
        self.key("PLAY")
        self.assertTrue(self.engine.beat.playing)

    def test_pads_play_and_live_does_not_record(self):
        self.engine.beat.play(self.box.now_ms())
        self.box.run(0.05)
        self.down("LIVE")
        self.assertFalse(self.c.live)
        self.pad(4)
        self.up("LIVE")
        self.assertFalse(self.engine.beat.is_on("clap", self.engine.beat.step))
        self.assertTrue(self.hw.played)

    def test_knobs_do_nothing_but_the_volume(self):
        before = dict(self.engine.project["sounds"]["kick"])
        echo = dict(self.engine.project["fx"]["echo"])
        for i in range(2):
            self.turn(i, 1.0)
            self.turn(i, 0.0)
        self.assertEqual(self.engine.project["sounds"]["kick"], before)
        self.turn(2, 0.5)                                    # knob 3 still sets the volume: a demo needs one
        self.turn(2, 0.9)
        self.assertAlmostEqual(self.engine.project["volume"], 0.9, places=2)
        self.assertEqual(self.engine.project["fx"]["echo"], echo)

    def test_project_mapping_to_volume_does_not_unlock_a_different_knob(self):
        self.box.send(**{"set": "knobs.tone", "v": {"target": "volume", "min": 0, "max": 1}})
        before = self.engine.project["volume"]
        self.turn(0, before)
        self.turn(0, 1.0)
        self.assertEqual(self.engine.project["volume"], before)

    def test_tilt_and_hand_do_nothing_even_when_always(self):
        self.box.send(**{"set": "moves.when", "v": "always"})
        self.box.send(**{"set": "moves.tilt_x", "v": {"target": "volume", "min": 0, "max": 1}})
        self.box.send(**{"set": "hand.distance", "v": {"target": "fx.drive", "min": 0, "max": 1}})
        volume = self.engine.project["volume"]
        self.hw.tilt_to(1.0, 0.0)
        self.hw.hand_at(1.0)
        self.box.run(0.3)
        self.assertEqual(self.engine.project["volume"], volume)
        self.assertEqual(self.engine.project["fx"]["drive"], 0)

    def test_built_in_gestures_are_off_except_toggle_play(self):
        self.box.send(**{"set": "hand.swipe_left", "v": "next_pattern"})
        self.box.send(**{"set": "hand.swipe_right", "v": "toggle_play"})
        self.engine.beat.copy_pattern()
        self.engine.beat.select(0)
        self.hw.swipe("left")
        self.box.run(0.05)
        self.assertEqual(self.engine.beat.current, 0)
        self.hw.swipe("right")
        self.box.run(0.05)
        self.assertTrue(self.engine.beat.playing)

    def test_lock_policy_table(self):
        for action in ("pad", "play", "gesture:toggle_play", "hook", "key_hook", "box_api", "link"):
            self.assertTrue(keymodel.allowed(action, True), action)
        for action in ("mode_key", "shift", "shift_combo", "shift_pad", "shift_knobs", "sheet", "live_record",
                       "knob", "tilt", "hand", "gesture:next_pattern", "gesture:randomize"):
            self.assertFalse(keymodel.allowed(action, True), action)
            self.assertTrue(keymodel.allowed(action, False), action)

    def test_a_locked_key_says_locked_once_in_two_seconds(self):
        self.key("STEP")
        self.assertEqual(self.big(), "LOCKED")
        self.engine.toasts.clear(self.box.now_ms())
        self.key("MUTE")                                       # too soon: no second toast
        self.assertEqual(self.big(), "")
        self.box.run(2.1)
        self.key("MUTE")
        self.assertEqual(self.big(), "LOCKED")


class LockTransitionTests(BoxCase):
    PROJECT = knob_test_project()             # a kick with fixed numbers (boxcase.py)
    def test_lock_clears_mode_shift_and_live(self):
        self.key("STEP")
        self.down("SHIFT")
        self.assertEqual(self.c.mode, "STEP")
        self.assertTrue(self.c.shift)
        self.lock(True)
        self.assertIsNone(self.c.mode)
        self.assertFalse(self.c.shift)
        self.assertFalse(self.c.live)

    def test_lock_while_live_held_stops_the_take(self):
        self.down("LIVE")
        self.assertTrue(self.c.live)
        self.lock(True)
        self.assertFalse(self.c.live)
        self.up("LIVE")                                        # the release of a dropped key is harmless
        self.assertFalse(self.c.live)

    def test_shift_held_then_lock_then_play_does_not_save(self):
        before = self.box.read_disk("project.json")
        self.engine.beat.tempo = 77
        self.down("SHIFT")
        self.lock(True)
        self.hw.press_key("PLAY")
        self.box.run(0.7)
        self.hw.release_key("PLAY")
        self.assertEqual(self.box.read_disk("project.json"), before)
        self.assertTrue(self.engine.beat.playing)              # it was just PLAY

    def test_unlock_makes_the_knobs_catch_again(self):
        self.lock(True)
        self.lock(False)
        self.turn(1, 1.0)                                      # decay is 350 ms: the knob has not caught it
        self.assertEqual(self.engine.project["sounds"]["kick"]["decay_ms"], 350)


class LockedHooksTests(BoxCase):
    MY_BOX = HOOKS

    def setUp(self):
        super().setUp()
        self.lock(True)

    def test_on_key_fires_for_locked_keys(self):
        self.key("STEP")
        self.key("SHIFT")
        self.assertEqual(team().keys, ["STEP", "SHIFT"])

    def test_no_locked_toast_when_the_team_handles_keys(self):
        self.key("STEP")
        self.assertEqual(self.big(), "")

    def test_pads_keep_playing_hooks_and_midi(self):
        self.box.send(**{"set": "midi.enabled", "v": True})
        self.pad(2)
        self.assertEqual(team().pads, [2])
        self.assertIn(("release", 2), team().events)
        self.assertIn((0x90, 38, 100, 1), self.hw.midi)
        self.assertIn((0x80, 38, 0, 1), self.hw.midi)

    def test_swipe_hooks_still_fire(self):
        self.hw.swipe("left")
        self.box.run(0.05)
        self.assertIn("swipe", team().events)


if __name__ == "__main__":
    unittest.main()
