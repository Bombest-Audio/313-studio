# Temporary shoulder-key substitute for the first board. Pure event adapter: face-key chords produce virtual
# SHIFT/LIVE edges before the regular Controls state machine sees them. The real GP1/GP0 edges still pass through.
CHORD_MS = 100      # how long a chord key waits for its partner. Real chords on the first box: 10 to 29 ms apart
CHORDS = {frozenset(("SOUND", "PATTERN")): "SHIFT", frozenset(("STEP", "MUTE")): "LIVE"}
CHORD_KEYS = frozenset(("SOUND", "PATTERN", "STEP", "MUTE"))


class SoftShoulders:
    def __init__(self):
        self.pending = None                 # a first key-down, held briefly to see if its partner arrives
        self.held_back = []                 # with SHIFT on: events that came while a key was pending (see feed)
        self.suppressed = set()             # chord keys whose releases must not reach Controls
        self.layer = None                   # virtual SHIFT or LIVE, latched until its chord is repeated
        self.real = set()                   # real shoulder switches held down, on a box that has them

    def reset(self):
        self.pending = None
        self.held_back = []
        self.suppressed.clear()
        self.layer = None
        self.real.clear()                   # the controls now treat every key as up, a real switch too

    def _toggle(self, target, at):
        """SHIFT (or LIVE) is down for the controls while its latch is on or its real switch is held. So a latch
        change only sends a key edge when the real switch is up; the screen is told either way."""
        out = []
        if self.layer:
            if self.layer not in self.real:
                out.append(("key", self.layer, False, at))
            out.append(("soft", self.layer, False, at))
        if self.layer == target:
            self.layer = None
        elif target == "LIVE" and (self.layer == "SHIFT" or "SHIFT" in self.real):
            # SHIFT + LIVE is undo, a one-shot job; SHIFT stays as it is (latched, or the real switch held).
            out = [("key", "LIVE", True, at), ("key", "LIVE", False, at)]
        else:
            self.layer = target
            if target not in self.real:
                out.append(("key", target, True, at))
            out.append(("soft", target, True, at))
        return out

    def _release_pending(self, out):
        """The waiting key turned out not to be a chord: it goes on, then whatever was held back behind it."""
        out.append(self.pending)
        out.extend(self.held_back)
        self.pending = None
        self.held_back = []

    def feed(self, events, now, locked=False):
        """Return events in time order, delaying only the four chord keys by at most CHORD_MS. With SHIFT on, a
        pad or key that comes while a chord key waits is held back with it, so the chord can still be the chord
        (SHIFT off) and not two SHIFT jobs (reset, copy). With SHIFT off nothing else waits: pads stay instant."""
        out = []
        if locked:
            self.reset()
            return events
        for ev in events:
            if ev[0] == "lost_input":
                # Presses were dropped, maybe the partner of a waiting key. The waiting key is dropped too: with
                # SHIFT on it could clear, copy or reset something nobody meant. The engine lets every key go next.
                self.reset()
                out.append(ev)
                continue
            at = ev[3] if len(ev) > 3 else now
            if ev[0] == "key" and ev[1] in ("SHIFT", "LIVE"):
                if ev[2]:
                    self.real.add(ev[1])
                else:
                    self.real.discard(ev[1])
                if self.layer == ev[1]:
                    continue                    # latched already: for the controls it stays down either way
            if self.pending and at - self.pending[3] >= CHORD_MS:
                self._release_pending(out)
            if ev[0] != "key" or ev[1] not in CHORD_KEYS:
                if self.pending and self.layer == "SHIFT":
                    self.held_back.append(ev)
                    continue
                if self.pending:
                    self._release_pending(out)
                out.append(ev)
                continue
            name, down = ev[1], ev[2]
            if not down and name in self.suppressed:
                self.suppressed.discard(name)
                continue
            if down and self.pending:
                target = CHORDS.get(frozenset((self.pending[1], name)))
                if target:
                    self.suppressed.update((self.pending[1], name))
                    out.extend(self.held_back)          # they came first, while the layer was still on
                    self.pending, self.held_back = None, []
                    out.extend(self._toggle(target, at))
                    continue
                self._release_pending(out)
            if down:
                self.pending = ev
            elif self.pending and self.pending[1] == name:
                self._release_pending(out)
                out.append(ev)
            else:
                out.append(ev)
        if self.pending and now - self.pending[3] >= CHORD_MS:
            self._release_pending(out)
        return out
