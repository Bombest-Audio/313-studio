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
    def __init__(self):
        self.used = LEFT
        self.auto = 0        # collections CircuitPython made by itself
        self.ours = []       # (time ms, ms to the next step) of each collection the engine made

    def mem_alloc(self):
        self.used += 4 * KB                  # garbage made since the last look
        if self.used >= CEILING:
            self.used = LEFT
            self.auto += 1
        return self.used

    def mem_free(self):
        return 150 * KB                      # what gc.mem_free() says on CircuitPython 10: always plenty


class CollectsBeforeCircuitPythonTests(BoxCase):
    def setUp(self):
        super().setUp()
        self.heap = PretendHeap()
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

    def test_stopped_beat_leaves_it_to_circuitpython(self):
        self.engine.beat.stop()
        self.box.run(3)
        self.assertEqual(self.heap.ours, [])
