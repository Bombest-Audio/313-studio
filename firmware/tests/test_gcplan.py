"""When to collect garbage in a gap between steps, and when to look at the heap at all (lib/box/gcplan.py).
On the box each heap reading walks the whole heap table (about 4.4 ms), so the plan reads as rarely as it safely can.
Run from the repo root: python3 -m unittest discover -s firmware/tests -v"""
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import boxcase  # noqa: E402,F401  (puts lib/ on the path)
from box.gcplan import GcPlan, LEARN_MS, SETTLED_MS  # noqa: E402

KB = 1024


def learned():
    """A plan that has seen CircuitPython collect at 240 KB in use (left 160 KB), filling 4 KB every 50 ms."""
    plan = GcPlan(free_below=48 * KB)
    now = 0
    for used in range(160 * KB, 244 * KB, 4 * KB):
        plan.due(used, 150 * KB, now)
        now += 50
    plan.due(160 * KB, 150 * KB, now)                      # memory in use drops: CircuitPython collected
    return plan, now


class GcPlanTest(unittest.TestCase):
    def test_low_free_memory_is_always_due(self):
        self.assertTrue(GcPlan(free_below=48 * KB).due(100 * KB, 40 * KB, 0))
        self.assertFalse(GcPlan(free_below=48 * KB).due(100 * KB, 60 * KB, 0))

    def test_learns_the_ceiling_from_an_automatic_collection(self):
        plan, now = learned()
        self.assertEqual(plan.ceiling, 240 * KB)
        self.assertEqual(plan.floor, 160 * KB)
        self.assertEqual(plan.threshold(), 220 * KB)          # three quarters of the room: 160 + 0.75 * 80
        self.assertFalse(plan.due(216 * KB, None, now + 50))
        self.assertTrue(plan.due(220 * KB, None, now + 100))

    def test_free_memory_rising_while_the_heap_grows_is_not_a_collection(self):
        """Seen on the box: CircuitPython added a heap piece and gc.mem_free() rose 22 KB with nothing collected."""
        plan = GcPlan(free_below=48 * KB)
        for i, (used, free) in enumerate(((180 * KB, 174 * KB), (184 * KB, 196 * KB), (188 * KB, 192 * KB))):
            plan.due(used, free, i * 50)
        self.assertIsNone(plan.ceiling)

    def test_its_own_collection_moves_the_floor_not_the_ceiling(self):
        plan, now = learned()
        plan.collected(now + 100)
        plan.due(152 * KB, None, now + 150)                   # the drop is ours; 4 KB of garbage since then
        self.assertEqual(plan.ceiling, 240 * KB)
        self.assertEqual(plan.floor, 148 * KB)

    def test_small_drops_are_not_collections(self):
        plan = GcPlan(free_below=48 * KB)
        for i, used in enumerate((200 * KB, 199 * KB, 201 * KB, 190 * KB)):
            plan.due(used, 150 * KB, i * 50)
        self.assertIsNone(plan.ceiling)

    def test_reads_rarely_when_the_next_collection_is_far(self):
        plan, now = learned()
        plan.due(164 * KB, None, now + 50)                    # 56 KB to go at 4 KB per 50 ms: 700 ms
        self.assertGreaterEqual(plan.next_read - (now + 50), 450)
        self.assertLessEqual(plan.next_read - (now + 50), SETTLED_MS)

    def test_reads_often_when_the_next_collection_is_near(self):
        plan, now = learned()
        plan.due(218 * KB, None, now + 50)
        self.assertEqual(plan.next_read, now + 100)

    def test_does_not_read_right_after_its_own_collection(self):
        plan, now = learned()
        plan.collected(now + 500)
        self.assertGreaterEqual(plan.next_read - (now + 500), 400)

    def test_until_it_has_a_ceiling_it_never_waits_long(self):
        plan = GcPlan(free_below=48 * KB)
        plan.due(100 * KB, 400 * KB, 0)
        plan.due(101 * KB, 399 * KB, 1000)                    # very slow: the free rule is far away
        self.assertLessEqual(plan.next_read - 1000, LEARN_MS)

    def test_stopping_does_not_treat_a_drop_during_idle_as_a_ceiling(self):
        plan, now = learned()
        plan.due(225 * KB, None, now + 50)
        plan.pause()
        self.assertEqual(plan.next_read, 0)
        plan.due(150 * KB, None, now + 700)
        self.assertEqual(plan.ceiling, 240 * KB)

    def test_a_past_fill_rate_decays_even_when_usage_is_flat(self):
        plan, now = learned()
        plan.due(200 * KB, None, now + 500)
        plan.due(200 * KB, None, now + 550)
        first_wait = plan.next_read - (now + 550)
        plan.due(200 * KB, None, now + 600)
        self.assertGreater(plan.next_read - (now + 600), first_wait)

    def test_unknown_readings_change_nothing(self):
        plan = GcPlan(free_below=48 * KB)
        self.assertFalse(plan.due(None, None, 0))
        self.assertIsNone(plan.ceiling)


if __name__ == "__main__":
    unittest.main()
