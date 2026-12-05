"""Which plug-in add-ons get their next short I2C step on this pass of the loop, so that no beat step is late.
Pure logic, tested on CPython (firmware/tests/test_addonbudget.py).

An add-on step (addonread.Addon.tick) is up to three I2C transfers. At 400 kHz each is well under a millisecond when
the chip answers at once, but CircuitPython waits as long as a chip holds the clock low, and a bus with a long cable
or a slow chip is slower. So the engine asks for add-on steps after the steps of the beat that are due have played
(engine.tick, then hw.tick_addons), and this plan spends only the time that is left:

- An add-on steps only if the time it is expected to take, plus GUARD_MS, ends before the next beat step. The
  expected time is the longest it took lately: a longer step replaces it, a shorter one brings it down halfway.
- One pass spends at most PASS_MS on add-ons, so a pad or key pressed meanwhile waits no longer than that. The
  rest wait for the next pass. The first step of a pass may go over PASS_MS (it still has to fit before the beat).
- A pass starts with the first add-on the last pass left waiting, so a slow add-on is not passed over forever:
  right after a beat step the whole gap is free, and it goes first.
- An add-on that has found no room for FORGET_MS halves its expected time and tries again. One slow step (a chip
  that held the bus once) is then not a reason to leave it waiting for the rest of the song.
- With no beat playing there is no step to keep on time, only the PASS_MS limit.

The clock counts whole ms, so a step that read 0 ms is counted as MIN_COST_MS.
"""

GUARD_MS = 3          # leave this much before the next beat step (the same as engine.SCREEN_GAP_MS)
PASS_MS = 4           # the most one pass spends on add-ons after its first step
FIRST_GUESS_MS = 2    # expected time of an add-on not measured yet
MIN_COST_MS = 1
FORGET_MS = 2000      # no room for this long: halve the expected time
SLOW_MS = 10          # say once when one add-on step takes this long


class AddonBudget:
    def __init__(self, log=None, guard_ms=GUARD_MS, pass_ms=PASS_MS):
        self.guard_ms = guard_ms
        self.pass_ms = pass_ms
        self._log = log
        self.cost = {}           # name -> expected ms for its next step
        self._waiting = {}       # name -> when (ms) it last started waiting for room before a beat step
        self._told = set()       # names already reported as slow
        self._start = 0          # index (in the order hw.py passes) where the next pass begins
        self.reset_stats()

    def reset_stats(self):
        """Counters for tools/bench_addons.py: steps taken, the longest step and pass (ms), times an add-on waited."""
        self.steps = 0
        self.longest_step = 0
        self.longest_pass = 0
        self.waits = 0

    @staticmethod
    def has_work(addons, now):
        """True if some add-on wants a step now. Cheap: no bus traffic. addons: [(name, addon), ...]."""
        for _, addon in addons:
            if addon.ready(now):
                return True
        return False

    def run(self, addons, bus, clock, next_step_at):
        """Step the add-ons that fit. addons: [(name, addon), ...], always in the same order. bus: what
        Addon.tick reads and writes (the caller holds the I2C lock). clock(): the engine's ms. next_step_at: when
        the next beat step plays (ms), or None with no beat playing. Returns the names stepped, in order."""
        count = len(addons)
        if not count:
            return []
        begin = clock()
        stepped = []
        left = None                              # index of the first add-on that waited
        for k in range(count):
            i = (self._start + k) % count
            name, addon = addons[i]
            now = clock()
            if not addon.ready(now):
                continue
            cost = self.cost.get(name, FIRST_GUESS_MS)
            if stepped and now - begin + cost > self.pass_ms:
                if left is None:
                    left = i
                continue
            if next_step_at is not None and next_step_at - now < cost + self.guard_ms:
                self._wait(name, now)
                if left is None:
                    left = i
                continue
            addon.tick(now, bus)
            took = clock() - now
            self._learn(name, took)
            stepped.append(name)
        took = clock() - begin
        if stepped and took > self.longest_pass:
            self.longest_pass = took
        self._start = left if left is not None else (self._start + 1) % count
        return stepped

    def _wait(self, name, now):
        self.waits += 1
        since = self._waiting.get(name)
        if since is None:
            self._waiting[name] = now
        elif now - since >= FORGET_MS:
            self.cost[name] = max(MIN_COST_MS, self.cost.get(name, FIRST_GUESS_MS) // 2)
            self._waiting[name] = now

    def _learn(self, name, took):
        self._waiting.pop(name, None)
        self.steps += 1
        if took > self.longest_step:
            self.longest_step = took
        took = max(MIN_COST_MS, took)
        old = self.cost.get(name)
        self.cost[name] = took if old is None or took >= old else (old + took + 1) // 2
        if took >= SLOW_MS and name not in self._told and self._log:
            self._told.add(name)
            self._log("%s add-on took %d ms for one read. It now waits for room between beat steps, "
                      "so it may update less often." % (name, took))
