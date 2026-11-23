"""When to collect garbage in a gap between steps, and when to look at the heap at all (lib/box/gcplan.py).
On the box each gc.mem_free() reading walks the whole heap table (about 4.4 ms), so the plan reads as rarely as it
safely can. It learns where CircuitPython collects by itself (free memory jumps up without the engine collecting)
and how fast free memory falls, and reads again only when the next collection could be near.
Run from the repo root: python3 -m unittest discover -s firmware/tests -v"""
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import boxcase  # noqa: E402,F401  (puts lib/ on the path)
from box.gcplan import GcPlan, LEARN_MS, SETTLED_MS  # noqa: E402

KB = 1024


def fall(plan, start_free, now=0, step_ms=50, per_step=5 * KB, stop=0):
    """Feed falling readings every step_ms; return (now, free) at the first one that is due, or None."""
    free = start_free
    while free > stop:
        if plan.due(free, now):
            return now, free
        free -= per_step
        now += step_ms
    return None


class GcPlanTest(unittest.TestCase):
    def test_low_free_memory_is_always_due(self):
        plan = GcPlan(free_below=48 * KB)
        self.assertTrue(plan.due(40 * KB, 0))
        self.assertFalse(GcPlan(free_below=48 * KB).due(60 * KB, 0))

    def test_nothing_learned_means_only_the_free_rule(self):
        plan = GcPlan(free_below=48 * KB)
        self.assertEqual(fall(plan, 300 * KB)[1], 45 * KB)       # the first reading at or under 48 KB

    def test_learns_where_circuitpython_collects(self):
        plan = GcPlan(free_below=48 * KB)
        fall(plan, 236 * KB, stop=146 * KB)                       # free falls to 151 KB...
        plan.due(236 * KB, 2000)                                  # ...then jumps: CircuitPython collected by itself
        self.assertEqual(plan.full, 151 * KB)
        self.assertEqual(plan.empty, 236 * KB)
        # next time: collect once three quarters of the room is used, 151 + (236 - 151) / 4 = 172.25 KB
        at = fall(plan, 231 * KB, now=2050)
        self.assertLessEqual(at[1], 173 * KB)
        self.assertGreater(at[1], 165 * KB)

    def test_its_own_collection_is_not_circuitpython_collecting(self):
        plan = GcPlan(free_below=48 * KB)
        fall(plan, 236 * KB, stop=146 * KB)
        plan.due(236 * KB, 2000)
        plan.collected(2100)                                       # the engine collected in a gap
        plan.due(240 * KB, 2150)                                   # free jumps, but that was ours
        self.assertEqual(plan.full, 151 * KB)
        self.assertEqual(plan.empty, 245 * KB)                     # 240 KB plus the 5 KB of garbage made in 50 ms

    def test_does_not_read_right_after_its_own_collection(self):
        plan = GcPlan(free_below=48 * KB)
        fall(plan, 236 * KB, stop=146 * KB)
        plan.due(236 * KB, 2000)
        plan.collected(2700)
        self.assertGreaterEqual(plan.next_read - 2700, 200)        # it knows roughly what a collection leaves

    def test_small_rises_are_not_collections(self):
        plan = GcPlan(free_below=48 * KB)
        for i, free in enumerate((200 * KB, 199 * KB, 201 * KB, 210 * KB)):   # an object let go is not a collection
            plan.due(free, i * 50)
        self.assertIsNone(plan.full)

    def test_reads_rarely_when_the_next_collection_is_far(self):
        plan = GcPlan(free_below=48 * KB)
        fall(plan, 236 * KB, stop=146 * KB)                        # learns the rate: 5 KB per 50 ms
        plan.due(236 * KB, 2000)
        plan.due(231 * KB, 2050)
        self.assertGreaterEqual(plan.next_read - 2050, 400)        # about 590 ms to go: wait three quarters of it
        self.assertLessEqual(plan.next_read - 2050, SETTLED_MS)

    def test_reads_often_when_the_next_collection_is_near(self):
        plan = GcPlan(free_below=48 * KB, check_ms=50)
        fall(plan, 236 * KB, stop=146 * KB)
        plan.due(236 * KB, 2000)
        plan.due(177 * KB, 2500)
        self.assertEqual(plan.next_read, 2550)

    def test_while_learning_it_never_waits_long(self):
        plan = GcPlan(free_below=48 * KB)
        plan.due(400 * KB, 0)
        plan.due(399 * KB, 1000)                                   # very slow fall: the free rule is far away
        self.assertLessEqual(plan.next_read - 1000, LEARN_MS)

    def test_unknown_readings_change_nothing(self):
        plan = GcPlan(free_below=48 * KB)
        self.assertFalse(plan.due(None, 0))
        self.assertIsNone(plan.full)


if __name__ == "__main__":
    unittest.main()
