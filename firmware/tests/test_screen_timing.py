"""Screen sends during playback must fit between the current time and the next scheduled step."""
import os
import sys
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "CIRCUITPY", "lib"))

from sim.simbox import SimBox  # noqa: E402
from box import engine as enginemod  # noqa: E402


def watch_steps(box):
    """Record the engine time of every tick where a step fired."""
    steps = []
    play = box.engine._play_beat_sounds

    def recording(now):
        fired = play(now)
        if fired:
            steps.append(now)
        return fired

    box.engine._play_beat_sounds = recording
    return steps


class ScreenTimingTests(unittest.TestCase):
    def setUp(self):
        self.box = SimBox()
        self.box.display.clock = self.box.now_ms
        self.box.run(2)                                  # past the splash
        self.box.display.refreshes = []

    def tearDown(self):
        self.box.close()

    def test_stopped_changes_are_sent_promptly(self):
        self.box.engine.screen_text("HELLO", 1)
        asked = self.box.now_ms()
        self.box.run(0.3)
        self.assertTrue(self.box.display.refreshes)
        self.assertLessEqual(self.box.display.refreshes[0] - asked, enginemod.SCREEN_MS + 10)
        self.assertFalse(self.box.display.dirty)

    def test_nothing_changed_sends_nothing(self):
        self.box.run(1)
        self.assertEqual(self.box.display.refreshes, [])

    def test_playing_sends_on_steps(self):
        steps = watch_steps(self.box)
        self.box.engine.beat.tempo = 120                 # a step every 125 ms
        self.box.engine.beat.play(self.box.now_ms())
        self.box.run(2)
        sent = self.box.display.refreshes
        self.assertGreaterEqual(len(sent), 15)           # the playhead moves every step, so nearly every step sends
        for t in sent:
            self.assertIn(t, steps, "screen sent at %d ms, not on a step" % t)

    def test_slow_beat_never_waits_too_long(self):
        steps = watch_steps(self.box)
        self.box.engine.beat.tempo = 40                  # a step every 375 ms
        self.box.engine.beat.play(self.box.now_ms())
        self.box.run(0.05)
        self.box.display.refreshes = []
        self.box.engine.screen_text("TURNED", 1)         # like a knob turn between steps
        asked = self.box.now_ms()
        self.box.run(0.4)
        first = self.box.display.refreshes[0]
        self.assertLessEqual(first - asked, enginemod.SCREEN_MS + 20)   # a small change fits the gap: no waiting
        self.assertTrue(steps)

    def test_a_change_between_steps_goes_out_in_the_gap(self):
        steps = watch_steps(self.box)
        self.box.engine.beat.tempo = 40                  # a step every 375 ms: plenty of room between steps
        self.box.engine.beat.play(self.box.now_ms())
        self.box.run(0.05)
        self.box.display.refreshes = []
        self.box.engine.screen_text("TURNED", 1)
        asked = self.box.now_ms()
        self.box.run(0.2)
        first = self.box.display.refreshes[0]
        self.assertLessEqual(first - asked, enginemod.SCREEN_MS + 10)
        self.assertNotIn(first, steps)

    def test_no_send_starts_too_close_to_the_next_step(self):
        engine = self.box.engine
        engine.beat.tempo = 120
        engine.beat.play(self.box.now_ms())
        self.box.run(0.05)
        due = engine.beat.next_at
        self.assertFalse(engine._room_before_step(due - 40, 40))
        self.assertFalse(engine._room_before_step(due - 41, 40))
        self.assertTrue(engine._room_before_step(due - 40 - enginemod.SCREEN_GAP_MS, 40))
        engine.beat.stop()
        self.assertFalse(engine._room_before_step(self.box.now_ms(), 5))

    def test_a_big_send_waits_for_a_step_or_a_gap_that_fits_it(self):
        """A takeover changing its text costs about 40 ms on the box. Started 15 ms before a step, it made the step
        25 to 45 ms late. Now it goes right after a step, or in a gap at least its own length."""
        steps = watch_steps(self.box)
        display = self.box.display
        display.send_cost = 40
        engine = self.box.engine
        engine.beat.tempo = 120                          # a step every 125 ms
        engine.beat.play(self.box.now_ms())
        self.box.run(0.05)
        display.refreshes = []
        gaps = []
        refresh = display.refresh

        def watching(now=None):
            due = engine.beat.next_at
            if display.dirty and self.box.now_ms() not in steps and due is not None:
                gaps.append(due - self.box.now_ms())
            refresh(now)
        display.refresh = watching
        for _ in range(12):                              # knob turns at odd moments
            engine.screen_text("TONE %d" % _, 1)
            engine._next_screen = 0
            self.box.run(0.073)
        self.assertTrue(gaps)
        for gap in gaps:
            self.assertGreaterEqual(gap, 40 + enginemod.SCREEN_GAP_MS, "a 40 ms send started %d ms before a step" % gap)

    def test_gap_is_checked_after_planning_the_send(self):
        engine, display = self.box.engine, self.box.display
        engine.beat.play(self.box.now_ms() + 45)
        display.dirty = True

        def plan():
            self.box.now += 0.01
            return 40

        display.send_ms = plan
        engine._screen(self.box.now_ms(), stepped=False)
        self.assertEqual(display.refreshes, [])
        self.assertTrue(display.dirty)

    def test_step_does_not_bypass_the_gap_check(self):
        engine, display = self.box.engine, self.box.display
        engine.beat.play(self.box.now_ms() + 20)
        display.send_cost = 40
        display.dirty = True

        engine._screen(self.box.now_ms(), stepped=True)
        self.assertEqual(display.refreshes, [])
        self.assertTrue(display.dirty)

        engine.beat.stop()
        engine._screen(self.box.now_ms(), stepped=False)
        self.assertEqual(len(display.refreshes), 1)


class GarbageTests(unittest.TestCase):
    """The engine collects garbage early, in a gap between steps, while the beat plays and the heap is getting full."""

    def setUp(self):
        self.box = SimBox()
        self.box.run(2)
        self.collected = []
        self.free = [10 ** 6]
        self.saved = enginemod._mem_free, enginemod._gc_collect
        enginemod._mem_free = lambda: self.free[0]
        enginemod._gc_collect = lambda: self.collected.append((self.box.engine.clock(), self.box.engine.beat.next_at))

    def tearDown(self):
        enginemod._mem_free, enginemod._gc_collect = self.saved
        self.box.close()

    def test_nothing_while_the_heap_has_room(self):
        self.box.engine.beat.play(self.box.now_ms())
        self.box.run(1)
        self.assertEqual(self.collected, [])

    def test_a_full_heap_is_collected_in_a_gap_before_the_next_step(self):
        engine = self.box.engine
        engine.beat.tempo = 120
        engine.beat.play(self.box.now_ms())
        self.box.run(0.1)
        self.free[0] = 1000
        self.box.run(0.5)
        self.assertTrue(self.collected)
        for at, due in self.collected:
            self.assertGreaterEqual(due - at, enginemod.GC_MS + enginemod.SCREEN_GAP_MS)
        times = [at for at, _ in self.collected]
        gaps = [b - a for a, b in zip(times, times[1:])]
        self.assertTrue(all(g >= enginemod.GC_CHECK_MS for g in gaps), gaps)

    def test_nothing_while_stopped(self):
        self.free[0] = 1000
        self.box.run(1)
        self.assertEqual(self.collected, [])


if __name__ == "__main__":
    unittest.main()
