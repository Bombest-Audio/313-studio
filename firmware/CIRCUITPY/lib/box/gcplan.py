"""When the engine should collect garbage in a gap between steps. Pure logic, tested on CPython.

CircuitPython 10 grows its heap in pieces (MICROPY_GC_SPLIT_HEAP_AUTO). The collector works inside the pieces it
already has, and collects by itself when they are full, wherever the loop is. gc.mem_free() also counts RAM it has
not handed to the collector yet, so it can say 145 KB free just before that happens (docs/research-phase3a.md).
So the plan watches gc.mem_alloc(): a big drop that the engine did not cause is CircuitPython collecting by itself.
The reading just before it is the ceiling. Next time the engine collects in a gap once three quarters of the room between the
floor (what was left after a collection) and the ceiling is taken, before CircuitPython would.
"""

MIN_DROP = 16 * 1024     # ignore small drops when looking for a collection


class GcPlan:
    def __init__(self, free_below):
        self.free_below = free_below
        self.ceiling = None      # bytes in use when CircuitPython last collected by itself
        self.floor = None        # bytes in use right after the last collection
        self._last = None

    @property
    def has_ceiling(self):
        """Whether the last readings give a usable allocation threshold."""
        return self.ceiling is not None and self.floor is not None and self.ceiling > self.floor

    def due(self, used, free):
        """A new reading of gc.mem_alloc() and gc.mem_free(). True when it is time to collect."""
        if used is None:
            return free is not None and free <= self.free_below
        if self._last is not None and self._last - used >= MIN_DROP:
            self.ceiling, self.floor = self._last, used
        self._last = used
        if free is not None and free <= self.free_below:
            return True
        if not self.has_ceiling:
            return False
        return used >= self.ceiling - (self.ceiling - self.floor) // 4

    def collected(self, used):
        """The engine collected: `used` is gc.mem_alloc() right after. Not a new ceiling."""
        self.floor = used
        self._last = used
