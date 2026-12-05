"""The engine collects garbage in a gap between steps, before CircuitPython would collect by itself
(lib/box/gcplan.py), and looks at the heap as rarely as it safely can. A pretend heap stands in for gc.mem_alloc()
and gc.mem_free(): memory in use grows with pretend time, CircuitPython "collects" whenever it reaches CEILING
(whether anyone reads it or not), and the engine's own collection empties it. Each reading costs READ_MS.
Run from the repo root: python3 -m unittest discover -s firmware/tests -v"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from boxcase import BoxCase  # noqa: E402
from box import engine as enginemod  # noqa: E402

KB = 1024
LEFT = 154 * KB          # in use right after a collection (frozen build, measured)
CEILING = 244 * KB       # in use when CircuitPython collects by itself (measured)
RATE = 100 * KB          # bytes of garbage a second (a 1,000-item list with pads, roughly)


class PretendHeap:
    READ_MS = 4.4        # each reading walks the whole heap table (measured on the frozen build)

    def __init__(self, box):
        self.box = box
        self.reads = 0
        self.auto = 0        # collections CircuitPython made by itself
        self.ours = []       # (time ms, ms to the next step) of each collection the engine made
        self.emptied_at = box.now

    def settle(self):
        """Count the collections CircuitPython made since the last look: it does not wait to be read."""
        while LEFT + RATE * (self.box.now - self.emptied_at) >= CEILING:
            self.emptied_at += (CEILING - LEFT) / RATE
            self.auto += 1

    def mem_alloc(self):
        self.box.now += self.READ_MS / 1000.0
        self.reads += 1
        self.settle()
        return int(LEFT + RATE * (self.box.now - self.emptied_at))

    def mem_free(self):
        self.box.now += self.READ_MS / 1000.0
        self.reads += 1
        return 150 * KB                       # what gc.mem_free() says on the frozen build: always plenty


class CollectsBeforeCircuitPythonTests(BoxCase):
    def setUp(self):
        super().setUp()
        self.heap = PretendHeap(self.box)
        for name, fake in (("_mem_alloc", self.heap.mem_alloc), ("_mem_free", self.heap.mem_free),
                           ("_gc_collect", self.collect)):
            self.addCleanup(setattr, enginemod, name, getattr(enginemod, name))
            setattr(enginemod, name, fake)
        self.engine.beat.play(self.box.now_ms())

    def collect(self):
        self.heap.settle()
        due = self.engine.beat.next_at
        self.heap.ours.append((self.box.now_ms(), due - self.box.now_ms()))
        self.heap.emptied_at = self.box.now

    def test_after_one_automatic_collection_the_engine_gets_ahead(self):
        self.box.run(10)
        self.heap.settle()
        self.assertEqual(self.heap.auto, 1)                  # it has to see one to learn where CircuitPython collects
        self.assertGreater(len(self.heap.ours), 5)
        for at, to_next in self.heap.ours:
            self.assertGreaterEqual(to_next, enginemod.GC_MS + enginemod.SCREEN_GAP_MS, "collected %d ms before a step" % to_next)

    def test_reads_the_heap_far_less_than_every_check(self):
        self.box.run(5)                                      # learned by now
        reads, start = self.heap.reads, self.box.now
        self.box.run(10)
        per_second = (self.heap.reads - reads) / (self.box.now - start)
        self.assertLess(per_second, 8)                       # it was 20 a second, 4.4 ms each

    def test_heap_read_waits_until_it_can_finish_before_the_next_step(self):
        now = self.box.now_ms()
        budget = enginemod.GC_READ_MS + enginemod.SCREEN_GAP_MS
        self.engine.beat._next_at = now + budget - 1
        self.engine._collect_in_gap()
        self.assertEqual(self.heap.reads, 0)
        self.assertEqual(self.engine._gc_reads, 0)
        self.assertEqual(self.engine._gc_plan.next_read, 0)

        self.engine.beat._next_at = now + budget
        self.engine._collect_in_gap()
        self.assertGreater(self.heap.reads, 0)
        self.assertEqual(self.engine._gc_reads, 1)

    def test_once_due_it_waits_for_a_gap_without_reading_again(self):
        plan = self.engine._gc_plan
        plan.due(100 * KB, 10 * KB, self.box.now_ms())       # due now: under the free rule
        self.engine._gc_due = True
        self.engine.beat._next_at = self.box.now_ms() + 5     # no gap yet
        reads = self.heap.reads
        for _ in range(5):
            self.engine._collect_in_gap()
        self.assertEqual(self.heap.reads, reads)
        self.assertEqual(self.heap.ours, [])

    def test_the_collection_has_to_fit_between_steps(self):
        self.engine._gc_due = True
        self.engine.beat._next_at = self.box.now_ms() + enginemod.GC_MS
        self.engine._collect_in_gap()
        self.assertEqual(self.heap.ours, [])
        self.engine.beat._next_at = self.box.now_ms() + enginemod.GC_MS + enginemod.SCREEN_GAP_MS + 5
        self.engine._collect_in_gap()
        self.assertEqual(len(self.heap.ours), 1)

    def test_a_stop_discards_the_due_decision_even_if_play_restarts_immediately(self):
        self.engine._gc_due = True
        self.engine.beat.stop()
        self.engine.beat.play(self.box.now_ms() + 50)
        reads = self.heap.reads
        self.engine._collect_in_gap()
        self.assertGreater(self.heap.reads, reads)
        self.assertEqual(self.heap.ours, [])

    def test_gap_is_checked_after_reading_the_heap(self):
        enginemod._mem_free = lambda: 10 * KB
        self.heap.READ_MS = 20
        self.engine.beat._next_at = self.box.now_ms() + enginemod.GC_READ_MS + enginemod.SCREEN_GAP_MS
        self.engine._collect_in_gap()
        self.assertEqual(self.heap.ours, [])
        self.assertTrue(self.engine._gc_due)

    def test_stopped_beat_leaves_it_to_circuitpython(self):
        self.engine.beat.stop()
        self.box.run(3)
        self.assertEqual(self.heap.ours, [])


class SlowReadingsTests(CollectsBeforeCircuitPythonTests):
    """With slower readings, a clock read before them would be far out of date by the time the gap is judged."""

    def setUp(self):
        super().setUp()
        self.heap.READ_MS = 12
