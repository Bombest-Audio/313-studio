"""When the engine should collect garbage in a gap between steps, and when to look at the heap at all.
Pure logic, tested on CPython.

CircuitPython 10 grows its heap in pieces (MICROPY_GC_SPLIT_HEAP_AUTO) and collects by itself when the pieces it has
are full, wherever the loop is (docs/research-phase3a.md). Free memory then jumps up. So the plan watches the one
reading gc.mem_free(): a jump of MIN_RISE or more that the engine did not cause is CircuitPython collecting. The
reading just before it is `full`, the one after it `empty`. Next time the engine collects in a gap once three
quarters of the room between them is used, before CircuitPython would. At or under free_below it always collects.

Each reading walks the whole heap table: about 4.4 ms on the box, longer than the collections it plans cost in a
second. So the plan also learns how fast free memory falls (the fastest fall seen lately), and reads again after
WAIT_SHARE of the time it predicts until a collection is due (never later than LEARN_MS while it is still learning,
SETTLED_MS after). It does not read right after the engine's own collection either: the next reading, corrected for
the garbage made since, says what the collection left.
"""

MIN_RISE = 16 * 1024     # a smaller rise is one object let go, not a collection
LEARN_MS = 200           # longest wait between readings before the plan has seen CircuitPython collect
SETTLED_MS = 500         # longest wait after that
RATE_DECAY = 0.9         # the fall rate is the fastest one seen lately, fading a little each reading
WAIT_SHARE = 0.75        # read again after this share of the predicted time to the next collection


class GcPlan:
    def __init__(self, free_below, check_ms=50):
        self.free_below = free_below
        self.check_ms = check_ms
        self.full = None         # free memory when CircuitPython last collected by itself
        self.empty = None        # free memory right after a collection
        self.next_read = 0       # when (ms) the next reading is worth its cost
        self._rate = 0.0         # how fast free memory falls, in bytes per ms
        self._last = None        # (free, ms) of the last reading
        self._ours = None        # when (ms) the engine collected, if it did since the last reading

    @property
    def learned(self):
        return self.full is not None and self.empty is not None and self.empty > self.full

    def threshold(self):
        """Collect in a gap at or under this much free memory."""
        if not self.learned:
            return self.free_below
        return max(self.free_below, self.full + (self.empty - self.full) // 4)

    def due(self, free, now):
        """A new reading of gc.mem_free() at time now (ms). True when it is time to collect. Sets next_read."""
        if free is None:
            return False
        last = self._last
        if last is not None:
            change, dt = free - last[0], now - last[1]
            if self._ours is not None:            # what the engine's own collection left, before the garbage since
                self.empty = int(free + self._rate * (now - self._ours))
            elif change >= MIN_RISE:
                self.full, self.empty = last[0], free
            elif change < 0 and dt > 0:
                self._rate = max(-change / dt, self._rate * RATE_DECAY)
        self._ours = None
        self._last = (free, now)
        limit = self.threshold()
        if free <= limit:
            self.next_read = now + self.check_ms
            return True
        self.next_read = now + self._wait(free, limit)
        return False

    def _wait(self, free, limit):
        """ms until a reading is worth it, from `free` now down to `limit` at the fall rate."""
        if self._rate <= 0:
            return self.check_ms
        wait = max(self.check_ms, (free - limit) / self._rate * WAIT_SHARE)
        return int(min(wait, SETTLED_MS if self.learned else LEARN_MS))

    def collected(self, now):
        """The engine collected at now (ms). The next reading's jump is ours, and sets `empty`. Until then, assume
        it left about as much as last time."""
        self._ours = now
        self.next_read = now + (self._wait(self.empty, self.threshold()) if self.learned else self.check_ms)
