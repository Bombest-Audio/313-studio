"""Hold-or-tap, SHIFT jobs and LIVE, the way docs/box-ux.md (A2, A3) describes them.
Pure Controls tests first, then the same rules on the real engine. Run from the repo root:
    python3 -m unittest discover -s firmware/tests -v"""
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from boxcase import BoxCase, knob_test_project  # noqa: E402
from box.controls import Controls  # noqa: E402
from box.keymodel import MODE_KEYS, TAP_MS  # noqa: E402

PADS = ["kick", "snare", "hat_closed"] + [None] * 13


class HoldOrTapTests(unittest.TestCase):
    def setUp(self):
        self.c = Controls()

    def test_mode_enters_on_key_down(self):
        self.assertEqual(self.c.key_down("STEP", 0), [("mode", "STEP")])
        self.assertEqual(self.c.mode, "STEP")

    def test_tap_under_350ms_latches(self):
        self.c.key_down("SOUND", 0)
        self.c.key_up("SOUND", TAP_MS - 1)
        self.assertEqual(self.c.mode, "SOUND")

    def test_tap_again_returns_home(self):
        self.c.key_down("SOUND", 0)
        self.c.key_up("SOUND", 100)
        self.c.key_down("SOUND", 500)
        self.c.key_up("SOUND", 600)
        self.assertIsNone(self.c.mode)

    def test_hold_with_pad_returns(self):
        self.c.key_down("SOUND", 0)
        self.c.pad_down(1, PADS, 200)
        self.c.key_up("SOUND", 1000)
        self.assertIsNone(self.c.mode)
        self.assertEqual(self.c.selected_pad, 1)              # the pick still happened

    def test_long_hold_is_peek(self):
        self.c.key_down("SOUND", 0)
        self.c.key_up("SOUND", TAP_MS + 1)
        self.assertIsNone(self.c.mode)

    def test_long_hold_inside_a_latched_mode_returns_to_it(self):
        self.c.key_down("STEP", 0)
        self.c.key_up("STEP", 100)
        self.c.key_down("MUTE", 1000)
        self.assertEqual(self.c.mode, "MUTE")
        self.c.key_up("MUTE", 2000)
        self.assertEqual(self.c.mode, "STEP")

    def test_short_press_with_pad_is_hold(self):
        self.c.key_down("SOUND", 0)
        self.c.pad_down(0, PADS, 50)
        self.c.key_up("SOUND", 100)                            # fast, but a pad was used: not a tap
        self.assertIsNone(self.c.mode)

    def test_empty_pad_still_counts_as_used(self):
        self.c.key_down("SOUND", 0)
        self.c.pad_down(9, PADS, 50)
        self.c.key_up("SOUND", 100)
        self.assertIsNone(self.c.mode)

    def test_knob_takeover_counts_as_used(self):
        self.c.key_down("TEMPO", 0)
        self.c.note_used()
        self.c.key_up("TEMPO", 100)
        self.assertIsNone(self.c.mode)

    def test_play_does_not_count_as_used(self):
        self.c.key_down("STEP", 0)
        self.c.key_down("PLAY", 20)
        self.c.key_up("PLAY", 60)
        self.c.key_up("STEP", 100)
        self.assertEqual(self.c.mode, "STEP")

    def test_hold_sound_inside_latched_step_returns_to_step(self):
        self.c.key_down("STEP", 0)
        self.c.key_up("STEP", 100)
        self.c.key_down("SOUND", 1000)
        self.c.pad_down(1, PADS, 1100)
        self.c.key_up("SOUND", 1300)
        self.assertEqual(self.c.mode, "STEP")
        self.assertEqual(self.c.selected_pad, 1)

    def test_second_mode_key_takes_hold(self):
        self.c.key_down("SOUND", 0)
        self.c.key_down("STEP", 50)
        self.assertEqual(self.c.mode, "STEP")
        self.c.key_up("SOUND", 80)                             # superseded: ignored
        self.assertEqual(self.c.mode, "STEP")
        self.c.key_up("STEP", 100)                             # a tap: latched
        self.assertEqual(self.c.mode, "STEP")

    def test_same_rule_all_five_keys(self):
        for key in MODE_KEYS:
            with self.subTest(key=key):
                c = Controls()
                c.key_down(key, 0)
                c.key_up(key, 100)
                self.assertEqual(c.mode, key)
                c.key_down(key, 200)
                c.key_up(key, 300)
                self.assertIsNone(c.mode)

    def test_sound_stays_latched_after_pick(self):
        self.c.key_down("SOUND", 0)
        self.c.key_up("SOUND", 100)
        acts = self.c.pad_down(1, PADS, 200)
        self.assertEqual(acts, [("select", 1), ("play_pad", 1)])
        self.assertEqual(self.c.mode, "SOUND")
        self.assertEqual(self.c.selected_pad, 1)

    def test_empty_pad_in_sound_mode_picks_nothing(self):
        self.c.key_down("SOUND", 0)
        self.c.key_up("SOUND", 100)
        self.assertEqual(self.c.pad_down(9, PADS, 200), [("toast", "PAD 10 EMPTY")])
        self.assertEqual(self.c.selected_pad, 0)


class LiveAndShiftTests(unittest.TestCase):
    def setUp(self):
        self.c = Controls()

    def test_mode_keys_ignored_while_live(self):
        self.c.key_down("LIVE", 0)
        self.assertEqual(self.c.key_down("STEP", 10), [("toast", "LET GO LIVE")])
        self.assertIsNone(self.c.mode)
        self.c.key_up("STEP", 20)
        self.assertIsNone(self.c.mode)

    def test_live_outranks_modes(self):
        self.c.key_down("STEP", 0)
        self.c.key_up("STEP", 100)
        self.c.key_down("LIVE", 200)
        acts = self.c.pad_down(0, PADS, 300)
        self.assertEqual(acts, [("play_pad", 0), ("record", "kick", 0)])

    def test_live_does_not_change_selection(self):
        self.c.key_down("LIVE", 0)
        self.c.pad_down(1, PADS, 10)
        self.assertEqual(self.c.selected_pad, 0)

    def test_shift_jobs_never_change_mode(self):
        jobs = {"STEP": "clear_sound", "PATTERN": "copy_pattern", "MUTE": "unmute_all",
                "SOUND": "reset_sound", "TEMPO": "reset_tempo"}
        for key, job in jobs.items():
            with self.subTest(key=key):
                c = Controls()
                c.key_down("SHIFT", 0)
                self.assertEqual(c.key_down(key, 10), [(job,)])
                c.key_up(key, 20)
                self.assertIsNone(c.mode)

    def test_shift_consumed_release_ignored(self):
        self.c.key_down("SHIFT", 0)
        self.c.key_down("STEP", 10)
        self.c.key_up("SHIFT", 20)                             # SHIFT first, then the key
        self.c.key_up("STEP", 30)
        self.assertIsNone(self.c.mode)

    def test_shift_live_is_undo_and_does_not_start_live(self):
        self.c.key_down("SHIFT", 0)
        self.assertEqual(self.c.key_down("LIVE", 10), [("undo",)])
        self.assertFalse(self.c.live)
        self.assertEqual(self.c.key_up("LIVE", 20), [])

    def test_shift_pad_selects_quietly(self):
        self.c.key_down("SHIFT", 0)
        self.assertEqual(self.c.pad_down(1, PADS, 10), [("select", 1)])
        self.assertEqual(self.c.selected_pad, 1)

    def test_shift_pad_works_in_a_mode_too(self):
        self.c.key_down("STEP", 0)
        self.c.key_up("STEP", 100)
        self.c.key_down("SHIFT", 200)
        self.assertEqual(self.c.pad_down(2, PADS, 300), [("select", 2)])
        self.assertEqual(self.c.mode, "STEP")

    def test_layer_priority_shift_over_tempo(self):
        self.c.key_down("TEMPO", 0)
        self.c.key_up("TEMPO", 100)
        self.assertEqual(self.c.knob_layer(), "tempo")
        self.c.key_down("SHIFT", 200)
        self.assertEqual(self.c.knob_layer(), "shift")

    def test_pattern_gap_refused(self):
        self.c.key_down("PATTERN", 0)
        self.c.key_up("PATTERN", 100)
        self.assertEqual(self.c.pad_down(1, PADS, 200, pattern_count=2), [("select_pattern", 1)])
        self.assertEqual(self.c.pad_down(2, PADS, 300, pattern_count=2), [("new_pattern", 2)])
        self.assertEqual(self.c.pad_down(3, PADS, 400, pattern_count=2), [("toast", "NO PAT 4")])

    def test_sixteen_patterns_is_the_limit(self):
        self.c.key_down("PATTERN", 0)
        self.c.key_up("PATTERN", 100)
        self.assertEqual(self.c.pad_down(15, PADS, 200, pattern_count=16), [("select_pattern", 15)])

    def test_tap_tempo_feedback_from_first_tap(self):
        self.c.key_down("TEMPO", 0)
        self.c.key_up("TEMPO", 100)
        first = self.c.pad_down(0, PADS, 1000)
        self.assertIn(("toast", "TAP AGAIN"), first)
        second = self.c.pad_down(0, PADS, 1500)               # 500 ms apart = 120 BPM
        self.assertIn(("tempo", 120), second)

    def test_tap_tempo_restarts_after_a_pause(self):
        self.c.key_down("TEMPO", 0)
        self.c.key_up("TEMPO", 100)
        self.c.pad_down(0, PADS, 1000)
        self.assertIn(("toast", "TAP AGAIN"), self.c.pad_down(0, PADS, 5000))


class KeyRulesOnTheBoxTests(BoxCase):
    PROJECT = knob_test_project()             # a kick with fixed numbers (boxcase.py)
    def test_peek_does_not_change_the_pick(self):
        self.key("SOUND")                                      # latch SOUND
        self.pad(1)
        self.assertEqual(self.engine.selected_sound(), "snare")
        self.assertEqual(self.c.mode, "SOUND")

    def test_hold_with_a_pad_goes_back_home(self):
        self.down("STEP")
        self.pad(3)
        self.up("STEP")
        self.assertIsNone(self.c.mode)
        self.assertTrue(self.engine.beat.is_on("kick", 3))     # the step was still toggled

    def test_picking_a_sound_says_its_name_in_the_note_line(self):
        self.key("SOUND")
        self.pad(1)
        self.assertEqual(self.big(), "SNARE")                  # a note under the label, not a takeover
        self.assertIsNone(self.box.display.snapshot()["view"]["take"])
        self.box.run(1.5)
        self.assertEqual(self.big(), "")                       # the note is gone after a second; the label stays
        self.assertEqual(self.box.display.snapshot()["top"], "SOUND")

    def test_shift_sound_resets_the_sound_to_its_recipe(self):
        self.engine.project["sounds"]["kick"]["decay_ms"] = 999
        self.down("SHIFT")
        self.key("SOUND")
        self.up("SHIFT")
        self.assertEqual(self.engine.project["sounds"]["kick"]["decay_ms"], 350)
        self.assertIsNone(self.c.mode)
        self.assertEqual(self.big(), "RESET KICK")

    def test_shift_tempo_resets_tempo_and_swing(self):
        self.engine.beat.tempo = 150
        self.engine.beat.swing = 0.4
        self.down("SHIFT")
        self.key("TEMPO")
        self.up("SHIFT")
        self.assertEqual(self.engine.beat.tempo, 120)
        self.assertEqual(self.engine.beat.swing, 0)

    def test_save_updates_what_reset_goes_back_to(self):
        self.engine.beat.tempo = 150
        self.engine.save()
        self.engine.beat.tempo = 90
        self.down("SHIFT")
        self.key("TEMPO")
        self.up("SHIFT")
        self.assertEqual(self.engine.beat.tempo, 150)

    def test_pattern_pad_makes_the_next_empty_pattern(self):
        self.key("PATTERN")
        self.pad(1)
        self.assertEqual(len(self.engine.beat.patterns), 2)
        self.assertEqual(self.engine.beat.current, 1)
        self.assertEqual(self.engine.beat.patterns[1], {})

    def test_pattern_pad_beyond_the_next_is_refused(self):
        self.key("PATTERN")
        self.pad(5)
        self.assertEqual(len(self.engine.beat.patterns), 1)
        self.assertEqual(self.big(), "NO P6")

    def test_live_while_stopped_plays_but_does_not_record(self):
        self.down("LIVE")
        self.pad(4)
        self.up("LIVE")
        self.assertFalse(self.engine.beat.is_on("clap", 0))
        self.assertTrue(self.hw.played)

    def test_save_needs_half_a_second(self):
        self.down("SHIFT")
        self.hw.press_key("PLAY")
        self.box.run(0.3)
        self.assertFalse(self.engine.beat.playing)             # SHIFT + PLAY never starts the beat
        before = self.box.read_disk("project.json")
        self.hw.release_key("PLAY")                            # let go early: nothing saved
        self.box.run(0.4)
        self.assertEqual(self.box.read_disk("project.json"), before)
        self.engine.beat.tempo = 133
        self.hw.press_key("PLAY")
        self.box.run(0.6)
        self.assertIn(b'"tempo": 133', self.box.read_disk("project.json"))
        self.hw.release_key("PLAY")
        self.up("SHIFT")
        self.assertFalse(self.engine.beat.playing)

    def test_save_fill_bar_progress(self):
        self.down("SHIFT")
        self.hw.press_key("PLAY")
        self.box.run(0.25)
        progress = self.c.save_progress(self.box.now_ms())
        self.assertTrue(0.3 < progress < 0.7)


if __name__ == "__main__":
    unittest.main()
