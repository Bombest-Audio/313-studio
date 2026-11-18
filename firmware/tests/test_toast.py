"""The big line's one message slot: priorities, team text, boot hold, resting text."""
import os
import sys
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "CIRCUITPY", "lib"))

from box.toast import Toasts, resting, display_name, ERROR, CONFIRM, EVENT  # noqa: E402


class ToastTests(unittest.TestCase):
    def setUp(self):
        self.t = Toasts()

    def text(self, now):
        cur = self.t.current(now)
        return cur[0] if cur else None

    def test_lower_priority_dropped(self):
        self.t.error("NO SAVE", 0)
        self.t.event("SNARE OFF", 100)
        self.assertEqual(self.text(200), "NO SAVE")

    def test_same_priority_newest_wins(self):
        self.t.event("ALL ON", 0)
        self.t.event("TAP AGAIN", 10)
        self.assertEqual(self.text(20), "TAP AGAIN")

    def test_higher_priority_replaces(self):
        self.t.event("ALL ON", 0)
        self.t.error("ERR L12", 10)
        self.assertEqual(self.t.current(20), ("ERR L12", ERROR))

    def test_expires_to_resting(self):
        self.t.event("ALL ON", 0)
        self.assertEqual(self.text(999), "ALL ON")
        self.assertIsNone(self.t.current(1000))

    def test_times_by_priority(self):
        self.t.confirm("SAVED", 0)
        self.assertEqual(self.text(1499), "SAVED")
        self.assertIsNone(self.t.current(1500))
        self.t.error("NO SAVE", 2000)
        self.assertEqual(self.text(4499), "NO SAVE")
        self.assertIsNone(self.t.current(4500))

    def test_expired_slot_takes_lower_priority(self):
        self.t.error("NO SAVE", 0)
        self.t.event("ALL ON", 3000)
        self.assertEqual(self.text(3001), "ALL ON")

    def test_team_text_queued_behind_error(self):
        self.t.error("ERR L12", 0)
        self.t.team("DROP!", 3, 100)
        self.assertEqual(self.text(200), "ERR L12")
        self.assertEqual(self.text(2500), "DROP!")           # error over: the waiting team text takes the slot
        self.assertEqual(self.text(5000), "DROP!")           # for the seconds the team asked for (3 s from 2500)
        self.assertIsNone(self.t.current(5500))

    def test_team_queue_is_one_deep_newest_wins(self):
        self.t.error("ERR L12", 0)
        self.t.team("ONE", 1, 10)
        self.t.team("TWO", 1, 20)
        self.assertEqual(self.text(2500), "TWO")

    def test_event_does_not_displace_waiting_team_text(self):
        self.t.error("ERR L12", 0)
        self.t.team("DROP!", 1, 10)
        self.t.event("ALL ON", 20)
        self.assertEqual(self.text(2500), "DROP!")

    def test_on_start_text_after_handoff(self):
        self.t.hold()
        self.t.team("MY BEAT!", 2, 0)
        self.t.error("ERR L3", 0)
        self.assertIsNone(self.t.current(1000))              # nothing shows while the boot runs
        self.t.release(4000)
        self.assertEqual(self.text(4001), "ERR L3")
        self.assertEqual(self.text(6600), "MY BEAT!")        # timers started at release: error 2.5 s, then the text

    def test_clear_returns_to_resting(self):
        self.t.team("HELLO", 5, 0)
        self.t.clear(10)
        self.assertIsNone(self.t.current(20))

    def test_clear_keeps_errors(self):
        self.t.error("ERR L1", 0)
        self.t.clear(10)
        self.assertEqual(self.text(20), "ERR L1")

    def test_text_cut_to_ten(self):
        self.t.event("ABCDEFGHIJKLMN", 0)
        self.assertEqual(self.text(1), "ABCDEFGHIJ")


class RestingTests(unittest.TestCase):
    def test_mode_change_never_blanks_pick(self):
        for mode in (None, "SOUND", "STEP", "MUTE"):
            self.assertEqual(resting(mode, "snare", 1, 120, "grid", ""), "SNARE")

    def test_pattern_and_tempo_resting(self):
        self.assertEqual(resting("PATTERN", "kick", 2, 120, "grid", ""), "PATTERN 2")
        self.assertEqual(resting("TEMPO", "kick", 2, 120, "grid", ""), "120 BPM")

    def test_play_view_resting(self):
        self.assertEqual(resting(None, "kick", 1, 96, "bpm", ""), "96 BPM")
        self.assertEqual(resting(None, "kick", 1, 96, "message", "DROP!"), "DROP!")
        self.assertEqual(resting(None, "kick", 1, 96, "message", ""), "KICK")
        self.assertEqual(resting(None, "kick", 1, 96, "sound", ""), "KICK")

    def test_display_name_everywhere(self):
        self.assertEqual(display_name("hat_closed"), "HAT CLOSED")
        self.assertEqual(display_name("a_very_long_sound_name"), "A VERY LON")
        self.assertEqual(display_name(None), "-")
        self.assertEqual(display_name("conga_high", 8), "CONGA HI")


if __name__ == "__main__":
    unittest.main()
