"""Beat changes for the controls rework: queued pattern switches, wrapping previous, add_empty, snapshots."""
import os
import sys
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "CIRCUITPY", "lib"))

from box.sequencer import Beat  # noqa: E402

STEP_MS = 125                    # 120 BPM


def beat_with(patterns=2):
    b = Beat()
    for _ in range(patterns - 1):
        b.patterns.append({})
    return b


def run_to_step(b, step, now):
    """Tick until the beat has played `step`. Returns the time of that step."""
    while b.step != step:
        now += STEP_MS
        b.tick(now)
    return now


class QueueTests(unittest.TestCase):
    def test_stopped_switches_at_once(self):
        b = beat_with()
        b.queue(1)
        self.assertEqual(b.current, 1)
        self.assertIsNone(b.queued)

    def test_playing_waits_for_the_end_of_the_bar(self):
        b = beat_with()
        b.play(0)
        now = run_to_step(b, 5, 0)
        b.queue(1)
        self.assertEqual((b.current, b.queued), (0, 1))
        now = run_to_step(b, 15, now)
        self.assertEqual(b.current, 0)
        run_to_step(b, 0, now)
        self.assertEqual((b.current, b.queued), (1, None))

    def test_queue_on_the_first_step_still_waits_a_whole_bar(self):
        b = beat_with()
        b.play(0)
        b.tick(0)
        self.assertEqual(b.step, 0)
        b.queue(1)
        self.assertEqual(b.current, 0)

    def test_a_second_pad_replaces_the_queued_one(self):
        b = beat_with(3)
        b.play(0)
        b.tick(0)
        b.queue(1)
        b.queue(2)
        self.assertEqual(b.queued, 2)

    def test_queueing_the_playing_pattern_cancels_the_wait(self):
        b = beat_with()
        b.play(0)
        b.tick(0)
        b.queue(1)
        b.queue(0)
        self.assertIsNone(b.queued)

    def test_sounds_of_the_new_pattern_play_on_step_one(self):
        b = beat_with()
        b.patterns[1] = {"snare": "x" + "." * 15}
        b.play(0)
        now = run_to_step(b, 3, 0)
        b.queue(1)
        due = []
        while b.step != 0 or not due:
            now += STEP_MS
            due = b.tick(now)
            if due and due[0][0] == 0:
                break
        self.assertEqual(due[0][1], ["snare"])

    def test_stop_and_select_clear_the_queue(self):
        b = beat_with()
        b.play(0)
        b.tick(0)
        b.queue(1)
        b.stop()
        self.assertIsNone(b.queued)
        b.play(0)
        b.tick(0)
        b.queue(1)
        b.select(0)
        self.assertIsNone(b.queued)

    def test_a_queued_pattern_ends_a_chain(self):
        """Picking one pattern means "play this one", so the chain stops and the pick arrives at the bar
        (test_chain.py has the rest of the chain rules)."""
        b = beat_with(3)
        b.set_chain([2, 0])
        b.play(0)
        now = run_to_step(b, 3, 0)
        b.queue(1)
        run_to_step(b, 0, now)
        self.assertEqual(b.current, 1)
        self.assertEqual(b.chain, [])
        self.assertIsNone(b.queued)


class PatternListTests(unittest.TestCase):
    def test_prev_pattern_wraps(self):
        b = beat_with(3)
        b.prev_pattern()
        self.assertEqual(b.current, 2)
        b.prev_pattern()
        self.assertEqual(b.current, 1)

    def test_add_empty_switches_and_stops_at_sixteen(self):
        b = Beat()
        b.set_step("kick", 0)
        self.assertTrue(b.add_empty())
        self.assertEqual((b.current, len(b.patterns), b.pattern()), (1, 2, {}))
        for _ in range(14):
            b.add_empty()
        self.assertFalse(b.add_empty())
        self.assertEqual(len(b.patterns), 16)

    def test_snapshot_and_restore(self):
        b = Beat()
        b.set_step("kick", 0)
        snap = b.snapshot()
        b.set_step("kick", 1)
        b.copy_pattern()
        b.restore(snap)
        self.assertEqual(len(b.patterns), 1)
        self.assertEqual(b.current, 0)
        self.assertTrue(b.is_on("kick", 0))
        self.assertFalse(b.is_on("kick", 1))

    def test_a_snapshot_is_not_changed_by_later_edits(self):
        b = Beat()
        b.set_step("kick", 0)
        snap = b.snapshot()
        b.set_step("kick", 5)
        b.restore(snap)
        b.set_step("kick", 9)                                  # editing after a restore must not touch the snapshot
        self.assertEqual(snap[0][0]["kick"], "x" + "." * 15)


if __name__ == "__main__":
    unittest.main()
