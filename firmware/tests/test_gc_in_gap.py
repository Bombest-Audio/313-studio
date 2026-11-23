"""The engine collects garbage in a gap between steps, before CircuitPython would collect by itself
(lib/box/gcplan.py). A pretend heap stands in for gc.mem_alloc() and gc.mem_free(): it fills a little on every
look, CircuitPython "collects" when it reaches the ceiling, and the engine's own collection empties it.
Run from the repo root: python3 -m unittest discover -s firmware/tests -v"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from boxcase import BoxCase  # noqa: E402
from box import engine as enginemod  # noqa: E402

KB = 1024
CEILING = 240 * KB       # where the pretend CircuitPython collects by itself
LEFT = 160 * KB          # what a collection leaves


class PretendHeap:
    """Each reading costs READ_MS on the pretend clock, like gc.mem_alloc() and gc.mem_free() on the box: both walk
    the whole heap table (about 4.4 ms each, measured on the frozen build)."""
    READ_MS = 4.4

    def __init__(self, box):
        self.box = box
        self.free_reads = 0
        self.used = LEFT
        self.auto = 0        # collections CircuitPython made by itself
        self.ours = []       # (time ms, ms to the next step) of each collection the engine made

    def mem_alloc(self):
        self.box.now += self.READ_MS / 1000.0
        self.used += 4 * KB                  # garbage made since the last look
        if self.used >= CEILING:
            self.used = LEFT
            self.auto += 1
        return self.used

    def mem_free(self):
        self.box.now += self.READ_MS / 1000.0
        self.free_reads += 1
        return 150 * KB                      # what gc.mem_free() says on CircuitPython 10: always plenty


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
        due = self.engine.beat.next_at
        self.heap.ours.append((self.box.now_ms(), due - self.box.now_ms()))
        self.heap.used = LEFT

    def test_after_one_automatic_collection_the_engine_gets_ahead(self):
        self.box.run(10)
        self.assertEqual(self.heap.auto, 1)                  # it has to see one to learn where the ceiling is
        self.assertGreater(len(self.heap.ours), 5)
        for at, to_next in self.heap.ours:
            self.assertGreaterEqual(to_next, enginemod.GC_MS + enginemod.SCREEN_GAP_MS, "collected %d ms before a step" % to_next)

    def test_once_it_knows_the_ceiling_it_reads_only_mem_alloc(self):
        self.box.run(10)
        reads = self.heap.free_reads
        self.box.run(5)
        self.assertEqual(self.heap.free_reads, reads)        # each reading stops the box for about 4 ms

    def test_looks_at_most_twenty_times_a_second(self):
        start = self.box.now
        self.box.run(10)                                     # slow readings stretch the pretend time a little
        self.assertLessEqual(self.engine._gc_reads, (self.box.now - start) * 20 + 2)

    def test_collection_and_floor_read_have_to_fit_between_steps(self):
        self.heap.READ_MS = 12
        plan = self.engine._gc_plan
        plan.due(240 * KB, None)
        plan.due(LEFT, None)
        self.heap.used = 225 * KB

        def collect():
            self.collect()
            self.box.now += 0.014

        enginemod._gc_collect = collect
        self.engine.beat._next_at = self.box.now_ms() + 12 + 22
        self.engine._collect_in_gap()
        self.assertEqual(self.heap.ours, [])

        self.box.now += 0.05
        self.engine.beat._next_at = self.box.now_ms() + 12 + 40
        self.engine._collect_in_gap()
        self.assertEqual(len(self.heap.ours), 1)
        self.assertLess(self.box.now_ms(), self.engine.beat.next_at)

    def test_unusable_ceiling_keeps_the_free_memory_backstop(self):
        plan = self.engine._gc_plan
        plan.due(240 * KB, None)
        plan.due(LEFT, None)
        plan.collected(241 * KB)
        enginemod._mem_alloc = lambda: 241 * KB
        enginemod._mem_free = lambda: 40 * KB
        self.engine.beat._next_at = self.box.now_ms() + 80
        self.engine._collect_in_gap()
        self.assertEqual(len(self.heap.ours), 1)

    def test_stopped_beat_leaves_it_to_circuitpython(self):
        self.engine.beat.stop()
        self.box.run(3)
        self.assertEqual(self.heap.ours, [])


class SlowReadingsTests(CollectsBeforeCircuitPythonTests):
    """With slower readings, a clock read before them would be far out of date by the time the gap is judged."""

    def setUp(self):
        super().setUp()
        self.heap.READ_MS = 12
