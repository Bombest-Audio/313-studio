# The beat: 16-step patterns, tempo, swing, chaining. Pure Python (no hardware, no clock of its own):
# the engine calls tick(now) and plays whatever it returns. Tests drive it with fake times.
# Times are whole milliseconds (ints) from clock.py. Floats are not used for times: CircuitPython floats
# lose precision as they grow, so after an hour switched on a float clock only moves in ~1 ms steps, ~30 ms after a day.
from .project import STEPS, MAX_PATTERNS, TEMPO_MIN, TEMPO_MAX, SWING_MAX, clamp, need_number
from .validate import is_index


LATE_STEPS = 2           # the most late steps played in one pass of the loop: after a stall, no burst


class Beat:
    # Only these names: box.beat.bpm = 140 is an AttributeError on a computer instead of doing nothing (api.SLOTS)
    __slots__ = ("patterns", "current", "chain", "_tempo", "_swing", "playing", "step", "_next_at", "_last_at", "_carry",
                 "_chain_pos", "_bars", "_queued", "due_patterns", "due_times", "on_change", "known")

    def __init__(self):
        self.patterns = [{}]
        self.current = 0
        self.chain = []
        self._tempo = 120
        self._swing = 0.0
        self.playing = False
        self.step = -1           # last step played, -1 before the first
        self._next_at = None     # time (ms) of the next step
        self._last_at = None     # time (ms) the last step played
        self._carry = 0          # leftover of 15000 / tempo that didn't fit in whole ms (see _step_length)
        self._chain_pos = 0
        self._bars = 0
        self._queued = None      # pattern to switch to when the bar ends (see queue)
        self.due_patterns = []   # for each step the last tick() returned: the pattern it belongs to
        self.due_times = []      # ... and the time (ms) that step was meant to play
        self.on_change = None    # engine hook: called with (field) when data changes, so the app/screen can refresh
        self.known = None        # engine hook: known() gives the project's sounds by name, so a pattern edit can't add
                                 # one that isn't there ("hihat" for "hat_closed" would sit in the pattern, never heard)

    # tempo and swing are properties so hooks can write box.beat.tempo += 5 and stay in range, and so a value
    # that is not a number is refused on the line that set it instead of stopping the beat later
    @property
    def tempo(self):
        return self._tempo

    @tempo.setter
    def tempo(self, bpm):
        self._tempo = clamp(int(round(need_number("tempo", bpm, "120"))), TEMPO_MIN, TEMPO_MAX)
        self._changed("tempo")

    @property
    def swing(self):
        return self._swing

    @swing.setter
    def swing(self, amount):
        self._swing = clamp(need_number("swing", amount, "0.2"), 0, SWING_MAX)

    def load(self, beat_section):
        self.patterns = [dict(p) for p in beat_section["patterns"]] or [{}]
        self.current = beat_section["current"]
        self.chain = list(beat_section["chain"])
        self._tempo = beat_section["tempo"]
        self._swing = beat_section["swing"]

    def dump(self):
        return {"tempo": self._tempo, "swing": self._swing, "current": self.current,
                "chain": list(self.chain), "patterns": [dict(p) for p in self.patterns]}

    def step_ms(self):
        """How long one 16th note lasts, in ms (may have a fraction: 83.33 at 180 BPM)."""
        return 15000.0 / self._tempo            # 60000 ms a minute / tempo / 4 sixteenths a beat

    def _step_length(self):
        """The next step's length in whole ms. 15000 / tempo rarely divides evenly, so the remainder is carried
        over and paid out as an extra 1 ms now and then. Over a bar the steps add up exactly; no drift."""
        length, extra = divmod(15000, self._tempo)
        self._carry += extra
        if self._carry >= self._tempo:
            self._carry -= self._tempo
            length += 1
        return length

    @property
    def next_at(self):
        """When the next step is due (ms), or None if stopped or just started without a timestamp."""
        return self._next_at if self.playing else None

    # transport
    def play(self, now=None):
        if not self.playing:
            self.playing = True
            self.step = -1
            self._next_at = now
            self._carry = 0
            self._chain_pos = 0
            self._bars = 0
            self._queued = None
            self._changed("playing")

    def stop(self):
        if self.playing:
            self.playing = False
            self._next_at = None
            self._queued = None
            self._changed("playing")

    def toggle_play(self, now=None):
        self.stop() if self.playing else self.play(now)

    def pending(self, now):
        """True if tick(now) has anything to do: a step is due, or the beat was only just started. The engine asks
        this first on every pass of the loop, because tick() makes three new lists each time, and garbage means
        more garbage collections, which each stop the box for about 14 ms."""
        return self.playing and (self._next_at is None or now >= self._next_at)

    def tick(self, now, most=LATE_STEPS):
        """Return a list of (step, [sound names]) whose time has come. Usually zero or one item;
        more if the loop stalled, capped at `most` (2) so a long stall doesn't fire a burst.
        due_patterns then holds the pattern each returned step belongs to, and due_times when it was meant to play."""
        if not self.playing:
            return []
        if self._next_at is None:
            self._next_at = now
        due = []
        self.due_patterns = []
        self.due_times = []
        while now >= self._next_at and len(due) < most:
            self._advance()
            self._last_at = self._next_at
            due.append((self.step, self._at(self.step)))
            self.due_patterns.append(self.current)   # two steps can come back at once, from two different patterns
            self.due_times.append(self._last_at)
            # swing: even 16ths (0-based odd steps) arrive late, the following step early by the same amount.
            # A small float is fine here: it is a length, not a time since power-on, and it's rounded straight away.
            shift = int(round(self.swing * self.step_ms()))
            self._next_at += self._step_length() + (shift if self.step % 2 == 0 else -shift)
        if now >= self._next_at:                 # still behind after the cap: resync instead of catching up
            self._next_at = now + self._step_length()
        return due

    def drop_late(self, now):
        """Give up on steps that are still overdue at `now`: the next step plays one step from now instead.
        tick() does this itself when it hits its cap. The engine calls it when a pass has used up its steps before
        reaching `now`, so that old steps are not left to turn up on the next pass, after things that came later."""
        if self.playing and self._next_at is not None and self._next_at < now:
            self._next_at = now + self._step_length()

    def _advance(self):
        self.step = (self.step + 1) % STEPS
        if self.step == 0 and self.chain:
            # start of a bar: the first bar plays chain[0], each later bar moves one along
            if self._bars > 0:
                self._chain_pos = (self._chain_pos + 1) % len(self.chain)
            self.current = self.chain[self._chain_pos]
            self._bars += 1
            self._queued = None                  # a chain decides the pattern, so a queued switch is dropped
        elif self.step == 0 and self._queued is not None:
            self.current = self._queued
            self._queued = None
            self._changed("current")

    def next_bar_pattern(self):
        """The pattern that plays when this bar ends: the chain's next one, a queued one, or the same again.
        _advance() makes the same choice when it gets there. A LIVE hit just before the downbeat belongs to that
        bar, so the engine asks ahead."""
        if self.chain:
            ahead = self._chain_pos + 1 if self._bars > 0 else self._chain_pos
            return self.chain[ahead % len(self.chain)]
        if self._queued is not None:
            return self._queued
        return self.current

    def nearest_step(self, now):
        """The step a hit at `now` belongs to: the step playing, or the next one if the hit came closer to it
        (a hit just before the beat). Stopped: step 0."""
        if not self.playing or self.step < 0 or self._next_at is None or self._last_at is None:
            return 0
        if self._next_at - now < now - self._last_at:
            return (self.step + 1) % STEPS
        return self.step

    # pattern editing
    def pattern(self, index=None):
        return self.patterns[self.current if index is None else index]

    def _step(self, step, before=False):
        """A step number from team code, checked: 0-15, or an error that says so (not IndexError). before: -1 is
        allowed too, what box.beat.step reads just after PLAY, before the first step."""
        if not is_index(step) or not (-1 if before else 0) <= step < STEPS:
            raise ValueError("steps are numbered 0 to %d. It got %r." % (STEPS - 1, step))
        return int(step)

    def _sound(self, sound):
        """A sound name from team code, checked against the project's sounds when the engine has said what they are."""
        sounds = self.known() if self.known else None
        if sounds is not None and (not isinstance(sound, str) or sound not in sounds):
            raise KeyError("no sound called %r. Your sounds: %s" % (sound, ", ".join(sounds)))
        return sound

    def _at(self, step):
        return [name for name, steps in self.pattern().items() if steps[step] == "x"]

    def sounds_at(self, step):
        """The sounds on this step of the pattern. Step -1 (no step played yet) has none."""
        step = self._step(step, True)
        return self._at(step) if step >= 0 else []

    def is_on(self, sound, step):
        step = self._step(step, True)
        return step >= 0 and self.pattern().get(sound, "." * STEPS)[step] == "x"

    def set_step(self, sound, step, on=True, pattern=None):
        """Turn one step of a sound on or off, in the current pattern or in the pattern with this index."""
        sound, step = self._sound(sound), self._step(step)
        target = self.pattern(pattern)
        row = list(target.get(sound, "." * STEPS))
        row[step] = "x" if on else "."
        target[sound] = "".join(row)
        self._changed("patterns")

    def toggle(self, sound, step):
        self.set_step(self._sound(sound), step, not self.is_on(sound, step))

    def clear(self):
        self.patterns[self.current] = {}
        self._changed("patterns")

    def clear_sound(self, sound):
        """Take one sound out of the current pattern."""
        self.pattern().pop(sound, None)
        self._changed("patterns")

    def copy_pattern(self):
        """Copy the current pattern into a new one at the end and switch to it. Returns False when all 16 are used."""
        if len(self.patterns) >= MAX_PATTERNS:
            return False
        self.patterns.append(dict(self.pattern()))
        self.select(len(self.patterns) - 1)
        self._changed("patterns")
        return True

    def randomize(self, sounds, rng, density=0.3):
        pat = {}
        for name in sounds:
            pat[name] = "".join("x" if rng() < density else "." for _ in range(STEPS))
        self.patterns[self.current] = pat
        self._changed("patterns")

    def set_chain(self, indexes):
        """Play these patterns in order, one bar each, round and round. An empty list turns the chain off.
        Patterns that don't exist are left out. Stopped, the first one shows at once. Playing, the bar that is
        playing finishes first, and the chain carries on from there."""
        chain = [i for i in indexes if isinstance(i, int) and not isinstance(i, bool) and 0 <= i < len(self.patterns)]
        # step is -1 between PLAY and the first step: no bar has been heard yet, so nothing counts as played.
        heard = self.playing and self.step >= 0
        old = self.chain
        if heard and self._bars > 0 and old and chain[:len(old)] == old:
            # The same chain again, or the same chain with more on the end (a third pad while PATTERN is held).
            # It keeps its place: the bars already played still count. Anything else is a new chain.
            self.chain = chain
        else:
            self.chain = chain
            self._chain_pos = 0
            # If the bar that is playing already is the chain's first pattern, it counts as the chain's first bar,
            # so the next bar is the second pattern. Otherwise the chain starts from its first pattern at the next bar.
            self._bars = 1 if chain and heard and self.current == chain[0] else 0
        self._queued = None
        if chain and not self.playing:
            self.current = chain[0]
            self._changed("current")
        self._changed("chain")

    def _end_chain(self):
        """Picking one pattern means "play this one": a chain would move on from it at the next bar."""
        if self.chain:
            self.chain = []
            self._changed("chain")

    def select(self, index):
        self._end_chain()
        self._queued = None
        index = clamp(int(index), 0, MAX_PATTERNS - 1)
        while len(self.patterns) <= index:
            self.patterns.append({})
        self.current = index
        self._changed("current")

    def next_pattern(self):
        """Next existing pattern, wrapping to the first. Use select(n) to make a new one."""
        self.select((self.current + 1) % len(self.patterns))

    def prev_pattern(self):
        """Previous existing pattern, wrapping to the last (next_pattern wraps the other way)."""
        self.select((self.current - 1) % len(self.patterns))

    def queue(self, index):
        """Switch to an existing pattern when the bar ends (step 1 comes round), so it never cuts a bar in half.
        Stopped, or asking for the pattern already playing, there is nothing to wait for."""
        index = clamp(int(index), 0, len(self.patterns) - 1)
        if not self.playing or index == self.current:
            self.select(index)
        else:
            self._end_chain()
            self._queued = index
            self._changed("queued")

    @property
    def queued(self):
        return self._queued

    def add_empty(self):
        """Add an empty pattern at the end and switch to it. Returns False when all 16 are used."""
        if len(self.patterns) >= MAX_PATTERNS:
            return False
        self.patterns.append({})
        self.select(len(self.patterns) - 1)
        self._changed("patterns")
        return True

    def snapshot(self):
        """A copy of every pattern and which one is current, for undo. Patterns hold only strings, so this is deep."""
        return ([dict(p) for p in self.patterns], self.current)

    def restore(self, snap):
        patterns, current = snap
        self.patterns = [dict(p) for p in patterns]
        self.current = min(current, len(self.patterns) - 1)
        kept = [i for i in self.chain if i < len(self.patterns)]           # a pattern in the chain may be gone again
        if kept != self.chain:
            self.chain = kept
            self._chain_pos = 0            # a shorter chain starts again. An untouched one keeps its place
            self._bars = 0
        self._queued = None
        self._changed("patterns")
        self._changed("current")

    def _changed(self, field):
        if self.on_change:
            self.on_change(field)
