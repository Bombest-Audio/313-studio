"""When the engine should collect garbage in a gap between steps, and when to look at the heap at all.
Pure logic, tested on CPython.

CircuitPython 10 grows its heap in pieces (MICROPY_GC_SPLIT_HEAP_AUTO) and collects by itself when the pieces it has
are full, wherever the loop is (docs/research-phase3a.md). The plan watches gc.mem_alloc(): a drop of MIN_DROP or
more that the engine did not cause is CircuitPython collecting. The reading before it is the ceiling, the one after
it the floor. Next time the engine collects in a gap once three quarters of the room between them is used, before
CircuitPython would. Memory in use never rises when the heap grows a piece, so the drops are real. (Free memory does
rise then, so gc.mem_free() would mistake growth for a collection.) A reading taken late can only make the ceiling
too low, which makes the engine collect a little early: the safe side. Until there is a ceiling, gc.mem_free() at or
under free_below is due too.

Each reading walks the whole heap table: about 4.4 ms on the box, more than the collections it plans cost in a
second. So the plan learns how fast memory fills (the fastest seen lately) and reads again after WAIT_SHARE of the
time it predicts until a collection is due (never later than LEARN_MS until it has a ceiling, SETTLED_MS after).
It does not read right after the engine's own collection: the next reading, corrected for the garbage made since,
says what the collection left.
"""

MIN_DROP = 16 * 1024     # a smaller drop is one object let go, not a collection
LEARN_MS = 200           # longest wait between readings until the plan has a ceiling
SETTLED_MS = 500         # longest wait after that
RATE_DECAY = 0.9         # the fill rate is the fastest one seen lately, fading a little each reading
WAIT_SHARE = 0.75        # read again after this share of the predicted time to the next collection


class GcPlan:
    def __init__(self, free_below, check_ms=50):
        self.free_below = free_below
        self.check_ms = check_ms
        self.ceiling = None      # bytes in use when CircuitPython last collected by itself
        self.floor = None        # bytes in use right after the last collection
        self.next_read = 0       # when (ms) the next reading is worth its cost
        self._used_rate = 0.0    # how fast memory in use grows, bytes per ms
        self._free_rate = 0.0    # how fast free memory falls, bytes per ms (used until there is a ceiling)
        self._last = None        # (used, free, ms) of the last reading
        self._ours = None        # when (ms) the engine collected, if it did since the last reading

    @property
    def has_ceiling(self):
        return self.ceiling is not None and self.floor is not None and self.ceiling > self.floor

    def threshold(self):
        """Collect in a gap once this many bytes are in use (only with a ceiling)."""
        return self.ceiling - (self.ceiling - self.floor) // 4

    def due(self, used, free, now):
        """A reading of gc.mem_alloc() (and gc.mem_free(), or None once there is a ceiling) at time now (ms).
        True when it is time to collect. Sets next_read."""
        if used is None:
            due = free is not None and free <= self.free_below
            self.next_read = now + self.check_ms
            return due
        last = self._last
        if last is not None:
            dt = now - last[2]
            if self._ours is not None:            # what the engine's collection left, before the garbage since
                self.floor = max(0, int(used - self._used_rate * (now - self._ours)))
            elif last[0] - used >= MIN_DROP:
                self.ceiling, self.floor = last[0], used
            elif dt > 0:
                if used > last[0]:
                    self._used_rate = max((used - last[0]) / dt, self._used_rate * RATE_DECAY)
                if free is not None and last[1] is not None and free < last[1]:
                    self._free_rate = max((last[1] - free) / dt, self._free_rate * RATE_DECAY)
        self._ours = None
        self._last = (used, free, now)
        if free is not None and free <= self.free_below:
            self.next_read = now + self.check_ms
            return True
        if self.has_ceiling:
            limit = self.threshold()
            if used >= limit:
                self.next_read = now + self.check_ms
                return True
            self.next_read = now + self._wait(limit - used, self._used_rate, SETTLED_MS)
        elif free is not None:
            self.next_read = now + self._wait(free - self.free_below, self._free_rate, LEARN_MS)
        else:
            self.next_read = now + self.check_ms
        return False

    def _wait(self, room, rate, longest):
        """ms until a reading is worth it: WAIT_SHARE of the time `room` bytes take at `rate`, within limits."""
        if rate <= 0:
            return self.check_ms
        return int(min(longest, max(self.check_ms, room / rate * WAIT_SHARE)))

    def collected(self, now):
        """The engine collected at now (ms). The next reading sets the floor. Until then, assume the collection left
        about what the last one did."""
        self._ours = now
        if self.has_ceiling:
            self.next_read = now + self._wait(self.threshold() - self.floor, self._used_rate, SETTLED_MS)
        else:
            self.next_read = now + self.check_ms
