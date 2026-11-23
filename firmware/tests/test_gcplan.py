"""When to collect garbage in a gap between steps (lib/box/gcplan.py). CircuitPython 10 grows its heap in pieces:
gc.mem_free() counts RAM it has not handed to the collector yet, so "free memory" stays high while the collector's
own areas fill up and it collects by itself. The plan watches gc.mem_alloc() instead and learns where that happens.
Run from the repo root: python3 -m unittest discover -s firmware/tests -v"""
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import boxcase  # noqa: E402,F401  (puts lib/ on the path)
from box.gcplan import GcPlan  # noqa: E402

KB = 1024


def climb(plan, start, stop, step=4 * KB, free=150 * KB):
    """Feed the plan rising 'used' readings; return the first one at which it says collect, or None."""
    used = start
    while used <= stop:
        if plan.due(used, free):
            return used
        used += step
    return None


class GcPlanTest(unittest.TestCase):
    def test_low_free_memory_is_always_due(self):
        plan = GcPlan(free_below=48 * KB)
        self.assertTrue(plan.due(100 * KB, 40 * KB))
        self.assertTrue(plan.due(None, 48 * KB))
        self.assertFalse(plan.due(100 * KB, 60 * KB))

    def test_nothing_learned_means_only_the_free_rule(self):
        plan = GcPlan(free_below=48 * KB)
        self.assertIsNone(climb(plan, 100 * KB, 400 * KB))

    def test_learns_the_ceiling_from_an_automatic_collection(self):
        plan = GcPlan(free_below=48 * KB)
        for used in range(150 * KB, 250 * KB, 10 * KB):
            plan.due(used, 150 * KB)            # used climbs to 240 KB...
        plan.due(160 * KB, 150 * KB)             # ...then drops: CircuitPython collected by itself
        self.assertEqual(plan.ceiling, 240 * KB)
        self.assertEqual(plan.floor, 160 * KB)
        # next time: collect once 75% of the room between floor and ceiling is used, 160 + 0.75 * 80 = 220 KB
        self.assertEqual(climb(plan, 164 * KB, 260 * KB), 220 * KB)

    def test_its_own_collection_moves_the_floor_not_the_ceiling(self):
        plan = GcPlan(free_below=48 * KB)
        for used in (200 * KB, 240 * KB, 160 * KB):
            plan.due(used, 150 * KB)
        plan.collected(150 * KB)                 # the engine collected in a gap
        self.assertEqual(plan.ceiling, 240 * KB)
        self.assertEqual(plan.floor, 150 * KB)
        plan.due(152 * KB, 150 * KB)             # the next reading starts from our own collection: no drop seen
        self.assertEqual(plan.ceiling, 240 * KB)

    def test_small_drops_are_not_collections(self):
        plan = GcPlan(free_below=48 * KB)
        for used in (200 * KB, 199 * KB, 201 * KB, 190 * KB):   # a big object let go is not a collection
            plan.due(used, 150 * KB)
        self.assertIsNone(plan.ceiling)

    def test_unknown_readings_change_nothing(self):
        plan = GcPlan(free_below=48 * KB)
        self.assertFalse(plan.due(None, None))
        self.assertIsNone(plan.ceiling)

    def test_a_later_automatic_collection_updates_the_ceiling(self):
        plan = GcPlan(free_below=48 * KB)
        for used in (200 * KB, 240 * KB, 160 * KB, 300 * KB, 170 * KB):   # the heap grew a piece
            plan.due(used, 150 * KB)
        self.assertEqual(plan.ceiling, 300 * KB)
        self.assertEqual(plan.floor, 170 * KB)


if __name__ == "__main__":
    unittest.main()
