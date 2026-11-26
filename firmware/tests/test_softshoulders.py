"""A box without shoulder switches: face-key chords supply SHIFT and LIVE without stealing single keys. The first real
SHIFT or LIVE press turns the chords off for good on that box."""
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


class FittedTests(unittest.TestCase):
    """A box with real shoulder switches: the first real SHIFT or LIVE press turns the chords off for good."""

    def setUp(self):
        self.calls = []
        self.s = SoftShoulders(on_fitted=lambda: self.calls.append(1))

    def test_first_real_press_makes_it_fitted_once(self):
        self.assertFalse(self.s.fitted)
        self.assertEqual(self.s.feed([key("SHIFT", True, 0)], 0), [key("SHIFT", True, 0)])
        self.assertTrue(self.s.fitted)
        self.s.feed([key("SHIFT", False, 50), key("LIVE", True, 60), key("LIVE", False, 90)], 90)
        self.assertEqual(self.calls, [1])

    def test_a_real_release_alone_does_not_fit(self):
        self.s.feed([key("SHIFT", False, 0)], 0)
        self.assertFalse(self.s.fitted)

    def test_after_fitting_chord_keys_pass_straight_through(self):
        self.s.feed([key("LIVE", True, 0), key("LIVE", False, 10)], 10)
        evs = [key("SOUND", True, 100), key("PATTERN", True, 120), key("SOUND", False, 150),
               key("PATTERN", False, 160)]
        self.assertEqual(self.s.feed(evs, 160), evs)
        self.assertIsNone(self.s.layer)
        self.assertIsNone(self.s.pending)

    def test_a_waiting_key_goes_on_first_in_order(self):
        self.s.feed([key("SOUND", True, 0)], 0)
        self.assertEqual(self.s.feed([key("SHIFT", True, 30)], 30), [key("SOUND", True, 0), key("SHIFT", True, 30)])

    def test_a_latched_layer_is_let_go_when_fitting(self):
        self.s.feed([key("SOUND", True, 0), key("PATTERN", True, 20)], 20)
        self.assertEqual(self.s.layer, "SHIFT")
        self.assertEqual(self.s.feed([key("LIVE", True, 500)], 500),
                         [key("SHIFT", False, 500), ("soft", "SHIFT", False, 500), key("LIVE", True, 500)])
        self.assertIsNone(self.s.layer)

    def test_a_latch_on_the_same_switch_is_not_pressed_twice(self):
        """SHIFT is latched (down for the controls) and the real SHIFT goes down: the controls keep it down, and its
        real release lets it go, so it is never stuck."""
        self.s.feed([key("SOUND", True, 0), key("PATTERN", True, 20)], 20)
        self.assertEqual(self.s.feed([key("SHIFT", True, 500)], 500), [("soft", "SHIFT", False, 500)])
        self.assertEqual(self.s.feed([key("SOUND", False, 510)], 510), [])        # its press was the chord
        self.assertEqual(self.s.feed([key("SHIFT", False, 600)], 600), [key("SHIFT", False, 600)])

    def test_reset_keeps_fitted(self):
        self.s.feed([key("SHIFT", True, 0)], 0)
        self.s.reset()
        self.assertTrue(self.s.fitted)
        self.assertEqual(self.s.feed([key("STEP", True, 100)], 100), [key("STEP", True, 100)])

    def test_a_real_press_while_locked_still_fits(self):
        self.assertEqual(self.s.feed([key("LIVE", True, 0)], 0, locked=True), [key("LIVE", True, 0)])
        self.assertTrue(self.s.fitted)
        self.assertEqual(self.calls, [1])

    def test_built_fitted_passes_through_from_the_start(self):
        s = SoftShoulders(fitted=True)
        self.assertEqual(s.feed([key("STEP", True, 0)], 0), [key("STEP", True, 0)])
        self.assertEqual(s.feed([key("MUTE", True, 20)], 20), [key("MUTE", True, 20)])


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

    def test_a_real_switch_turns_the_chords_off_and_is_remembered(self):
        engine = self.box.engine
        self.assertFalse(engine.soft_shoulders.fitted)
        self.assertFalse(os.path.exists(os.path.join(self.box.root, "shoulders")))
        self.box.hw.press_key("SHIFT")
        self.box.run(.05)
        self.assertTrue(engine.controls.shift)
        self.box.hw.release_key("SHIFT")
        self.box.run(.05)
        self.assertFalse(engine.controls.shift)
        self.assertTrue(engine.soft_shoulders.fitted)
        self.assertEqual(self.box.read_disk("shoulders"), b"fitted\n")
        self.chord("SOUND", "PATTERN")
        self.assertFalse(engine.controls.shift)            # the chord is two plain key presses now
        self.box.hw.press_key("STEP")
        self.box.run(.01)
        self.assertEqual(engine.controls.mode, "STEP")     # no wait for a partner

    def test_the_marker_is_written_once(self):
        engine = self.box.engine
        writes = []
        real = engine._shoulders_fitted
        engine.soft_shoulders.on_fitted = lambda: (writes.append(1), real())
        for _ in range(3):
            self.box.hw.press_key("LIVE")
            self.box.run(.05)
            self.box.hw.release_key("LIVE")
            self.box.run(.05)
        self.assertEqual(len(writes), 1)

    def test_a_box_with_the_marker_starts_with_the_chords_off(self):
        self.box.disk("fitted\n", "shoulders")
        self.box.reboot()
        self.box.run(1.7)
        self.assertTrue(self.box.engine.soft_shoulders.fitted)
        self.chord("STEP", "MUTE")
        self.assertFalse(self.box.engine.controls.live)

    def test_a_read_only_drive_keeps_the_box_playing(self):
        engine = self.box.engine
        engine.root = os.path.join(self.box.root, "no_such_folder")    # every write fails with OSError
        self.box.hw.press_key("SHIFT")
        self.box.run(.05)
        self.box.hw.release_key("SHIFT")
        self.box.run(.05)
        self.assertTrue(engine.soft_shoulders.fitted)
        played = len(self.box.hw.played)
        self.box.hw.press_pad(0)
        self.box.run(.05)
        self.assertEqual(len(self.box.hw.played), played + 1)

    def test_a_latched_shift_is_let_go_when_a_real_live_is_pressed(self):
        c = self.box.engine.controls
        self.chord("SOUND", "PATTERN")
        self.assertTrue(c.shift)
        self.box.hw.press_key("LIVE")
        self.box.run(.05)
        self.assertFalse(c.shift)
        self.assertTrue(c.live)
        self.box.hw.release_key("LIVE")
        self.box.run(.05)
        self.assertFalse(c.live)

    def test_a_latched_live_hands_over_to_the_real_live_switch(self):
        c = self.box.engine.controls
        self.chord("STEP", "MUTE")
        self.box.hw.press_key("LIVE")
        self.box.run(.05)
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
