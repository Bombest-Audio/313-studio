"""The first box has no shoulder switches. Face-key chords supply SHIFT and LIVE without stealing single keys."""
import os
import sys
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "CIRCUITPY", "lib"))
from box.softshoulders import CHORD_MS, SoftShoulders  # noqa: E402
sys.path.insert(0, ROOT)
from sim.simbox import SimBox  # noqa: E402


def key(name, down, at):
    return ("key", name, down, at)


class SoftShoulderTests(unittest.TestCase):
    def setUp(self):
        self.s = SoftShoulders()

    def test_a_single_key_keeps_its_down_and_up(self):
        self.assertEqual(self.s.feed([key("SOUND", True, 0)], 0), [])
        self.assertEqual(self.s.feed([], CHORD_MS), [key("SOUND", True, 0)])
        self.assertEqual(self.s.feed([key("SOUND", False, 280)], 280), [key("SOUND", False, 280)])

    def test_the_wait_is_short_enough_not_to_feel_late(self):
        """Every SOUND, PATTERN, STEP and MUTE press waits this long. Real chords on the first box landed 10 to 29
        ms apart, so 100 ms catches them with room to spare, and a mode key never feels slow."""
        self.assertLessEqual(CHORD_MS, 100)
        self.assertGreater(CHORD_MS, 29)

    def test_fast_tap_is_delivered_as_a_tap(self):
        self.s.feed([key("STEP", True, 0)], 0)
        self.assertEqual(self.s.feed([key("STEP", False, 60)], 60),
                         [key("STEP", True, 0), key("STEP", False, 60)])

    def test_shift_chord_toggles_without_running_either_key(self):
        self.s.feed([key("SOUND", True, 0)], 0)
        self.assertEqual(self.s.feed([key("PATTERN", True, 40)], 40),
                         [key("SHIFT", True, 40), ("soft", "SHIFT", True, 40)])
        self.assertEqual(self.s.feed([key("SOUND", False, 80), key("PATTERN", False, 90)], 90), [])
        self.s.feed([key("PATTERN", True, 1000)], 1000)
        self.assertEqual(self.s.feed([key("SOUND", True, 1040)], 1040),
                         [key("SHIFT", False, 1040), ("soft", "SHIFT", False, 1040)])

    def test_live_chord_toggles_and_shift_live_is_one_undo(self):
        self.s.feed([key("STEP", True, 0)], 0)
        self.assertEqual(self.s.feed([key("MUTE", True, 40)], 40),
                         [key("LIVE", True, 40), ("soft", "LIVE", True, 40)])
        self.s.feed([key("STEP", False, 50), key("MUTE", False, 60)], 60)
        self.s.feed([key("SOUND", True, 1000)], 1000)
        self.assertEqual(self.s.feed([key("PATTERN", True, 1040)], 1040),
                         [key("LIVE", False, 1040), ("soft", "LIVE", False, 1040),
                          key("SHIFT", True, 1040), ("soft", "SHIFT", True, 1040)])
        self.s.feed([key("SOUND", False, 1050), key("PATTERN", False, 1060)], 1060)
        self.s.feed([key("STEP", True, 2000)], 2000)
        self.assertEqual(self.s.feed([key("MUTE", True, 2040)], 2040),
                         [key("LIVE", True, 2040), key("LIVE", False, 2040)])
        self.assertEqual(self.s.layer, "SHIFT")

    def test_pad_and_play_are_not_delayed(self):
        self.s.feed([key("SOUND", True, 0)], 0)
        pad = ("pad", 0, True, 30)
        self.assertEqual(self.s.feed([pad, key("PLAY", True, 40)], 40),
                         [key("SOUND", True, 0), pad, key("PLAY", True, 40)])

    def test_lost_input_or_demo_lock_clears_pending_state(self):
        self.s.feed([key("SOUND", True, 0)], 0)
        self.s.reset()
        self.assertEqual(self.s.feed([], 200), [])
        self.s.feed([key("SOUND", True, 300)], 300)
        self.assertEqual(self.s.feed([key("PATTERN", True, 320)], 320, locked=True),
                         [key("PATTERN", True, 320)])


class EngineChordTests(unittest.TestCase):
    def setUp(self):
        self.box = SimBox()
        self.addCleanup(self.box.close)
        self.box.run(1.7)

    def chord(self, first, second):
        self.box.hw.press_key(first)
        self.box.run(.04)
        self.box.hw.press_key(second)
        self.box.run(.04)
        self.box.hw.release_key(first)
        self.box.hw.release_key(second)
        self.box.run(.15)

    def test_shift_chord_leaves_face_keys_free_for_second_jobs(self):
        self.chord("SOUND", "PATTERN")
        self.assertTrue(self.box.engine.controls.shift)
        self.assertIsNone(self.box.engine.controls.mode)
        self.assertEqual(self.box.engine.toasts.current(self.box.now_ms())[0], "SHIFT ON")
        self.box.engine.beat.set_step("kick", 0, True)
        self.box.hw.press_key("STEP")
        self.box.run(.3)
        self.assertEqual(self.box.engine.beat.pattern().get("kick", "." * 16)[0], ".")
        self.chord("SOUND", "PATTERN")
        self.assertFalse(self.box.engine.controls.shift)

    def tap(self, name):
        self.box.hw.press_key(name)
        self.box.run(.04)
        self.box.hw.release_key(name)
        self.box.run(.15)

    def two_hits_with_the_live_chord(self):
        engine = self.box.engine
        engine.beat.patterns[0] = {}
        engine.beat.play(self.box.now_ms())
        self.chord("STEP", "MUTE")
        for n in (0, 1):
            self.box.hw.press_pad(n)
            self.box.run(.04)
            self.box.hw.release_pad(n)
            self.box.run(.2)
        self.assertNotEqual(engine.beat.pattern(), {})

    def test_a_lone_mode_key_tap_still_opens_its_mode(self):
        self.tap("SOUND")
        self.assertEqual(self.box.engine.controls.mode, "SOUND")

    def test_a_mode_key_held_past_the_wait_is_still_a_hold(self):
        """Held, STEP works while it is down and the box goes home when it comes up. Tapped, it stays in STEP."""
        self.box.hw.press_key("STEP")
        self.box.run(.5)
        self.assertEqual(self.box.engine.controls.mode, "STEP")
        self.box.hw.release_key("STEP")
        self.box.run(.15)
        self.assertIsNone(self.box.engine.controls.mode)

    def test_locking_during_a_live_take_keeps_the_take_as_one_undo(self):
        """The take ends when the box is locked, so it can still be undone after unlocking."""
        self.two_hits_with_the_live_chord()
        self.box.send(set="demo_lock", v=True)
        self.box.run(.1)
        self.assertFalse(self.box.engine.controls.live)
        self.box.send(set="demo_lock", v=False)
        self.box.run(.1)
        self.chord("SOUND", "PATTERN")                     # SHIFT
        self.chord("STEP", "MUTE")                         # with SHIFT on: undo
        self.assertEqual(self.box.engine.beat.pattern(), {})

    def test_after_a_lock_a_latched_shift_is_gone(self):
        """Unlocked, a pad plays its sound again: the box is not left in a SHIFT nobody can see."""
        self.chord("SOUND", "PATTERN")
        self.box.send(set="demo_lock", v=True)
        self.box.run(.1)
        self.box.send(set="demo_lock", v=False)
        self.box.run(.1)
        self.assertFalse(self.box.engine.controls.shift)
        played = len(self.box.hw.played)
        self.box.hw.press_pad(0)
        self.box.run(.05)
        self.assertEqual(len(self.box.hw.played), played + 1)
        self.chord("SOUND", "PATTERN")                     # and the next chord turns SHIFT on, not off
        self.assertTrue(self.box.engine.controls.shift)

    def test_lost_input_never_lets_a_waiting_key_run_a_shift_job(self):
        """SHIFT is latched and STEP is waiting for a partner when presses are lost. The partner may be among them,
        so STEP must not go on to clear the sound."""
        engine = self.box.engine
        self.chord("SOUND", "PATTERN")
        engine.beat.set_step("kick", 0, True)
        t = self.box.now_ms()
        self.box.hw._events = [("key", "STEP", True, t), ("lost_input",)]
        self.box.run(.3)
        self.assertEqual(engine.beat.pattern().get("kick", "." * 16)[0], "x")

    def test_unlocking_a_box_that_is_not_locked_changes_nothing(self):
        """The app may send demo_lock false twice. A latched SHIFT must still go off with one chord."""
        self.chord("SOUND", "PATTERN")
        self.box.send(set="demo_lock", v=False)
        self.box.run(.1)
        self.assertTrue(self.box.engine.controls.shift)
        self.chord("SOUND", "PATTERN")
        self.assertFalse(self.box.engine.controls.shift)

    def test_a_pad_between_the_chord_keys_does_not_turn_the_chord_into_shift_jobs(self):
        """SHIFT on, then SOUND, a pad and PATTERN inside the wait. That is the chord that turns SHIFT off, with a
        pad on the way: it must not reset the sound (SHIFT + SOUND) and copy the pattern (SHIFT + PATTERN)."""
        engine = self.box.engine
        self.chord("SOUND", "PATTERN")
        patterns = len(engine.beat.patterns)
        name = engine.selected_sound()                     # the pad below picks another one (SHIFT + pad)
        engine.project["sounds"][name]["decay_ms"] = 200
        t = self.box.now_ms()
        self.box.hw._events = [("key", "SOUND", True, t), ("pad", 4, True, t + 20), ("pad", 4, False, t + 30),
                               ("key", "PATTERN", True, t + 40), ("key", "SOUND", False, t + 60),
                               ("key", "PATTERN", False, t + 70)]
        self.box.run(.3)
        self.assertFalse(engine.controls.shift)
        self.assertEqual(len(engine.beat.patterns), patterns)
        self.assertEqual(engine.project["sounds"][name]["decay_ms"], 200)       # not reset

    def test_with_the_real_shift_held_the_live_chord_is_undo_not_live(self):
        """A box with shoulder switches: SHIFT held + STEP + MUTE is SHIFT + LIVE, one undo. The screen must not
        say LIVE ON, and the next chord, once SHIFT is let go, must turn LIVE on."""
        engine = self.box.engine
        self.box.hw.press_key("SHIFT")
        self.box.run(.05)
        self.chord("STEP", "MUTE")
        self.assertFalse(engine.controls.live)
        self.assertNotEqual(engine.toasts.current(self.box.now_ms())[0], "LIVE ON")
        self.box.hw.release_key("SHIFT")
        self.box.run(.05)
        self.chord("STEP", "MUTE")
        self.assertTrue(engine.controls.live)

    def test_a_real_shift_held_stays_on_when_the_chord_turns_its_latch_off(self):
        """SHIFT is on while either the latch or the real switch is: one letting go must not end the other."""
        c = self.box.engine.controls
        self.chord("SOUND", "PATTERN")                     # latch on
        self.box.hw.press_key("SHIFT")
        self.box.run(.05)
        self.chord("SOUND", "PATTERN")                     # latch off, the switch still held
        self.assertTrue(c.shift)
        self.box.hw.release_key("SHIFT")
        self.box.run(.05)
        self.assertFalse(c.shift)

    def test_a_latch_stays_on_when_the_real_shift_is_let_go(self):
        c = self.box.engine.controls
        self.box.hw.press_key("SHIFT")
        self.box.run(.05)
        self.chord("SOUND", "PATTERN")                     # latch on, while the switch is held
        self.box.hw.release_key("SHIFT")
        self.box.run(.05)
        self.assertTrue(c.shift)
        self.chord("SOUND", "PATTERN")
        self.assertFalse(c.shift)

    def test_a_real_live_held_stays_on_when_the_chord_turns_its_latch_off(self):
        c = self.box.engine.controls
        self.chord("STEP", "MUTE")
        self.box.hw.press_key("LIVE")
        self.box.run(.05)
        self.chord("STEP", "MUTE")
        self.assertTrue(c.live)
        self.box.hw.release_key("LIVE")
        self.box.run(.05)
        self.assertFalse(c.live)

    def test_live_chord_records_and_exits(self):
        self.box.engine.beat.patterns[0] = {}
        self.box.engine.beat.play(self.box.now_ms())
        self.chord("STEP", "MUTE")
        self.assertTrue(self.box.engine.controls.live)
        self.assertIsNone(self.box.engine.controls.mode)
        self.assertEqual(self.box.engine.toasts.current(self.box.now_ms())[0], "LIVE ON")
        self.box.hw.press_pad(0)
        self.box.run(.04)
        self.box.hw.release_pad(0)
        self.box.run(.04)
        self.assertIn("x", self.box.engine.beat.pattern()["kick"])
        self.chord("STEP", "MUTE")
        self.assertFalse(self.box.engine.controls.live)


if __name__ == "__main__":
    unittest.main()
