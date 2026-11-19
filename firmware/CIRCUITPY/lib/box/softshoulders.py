# Temporary shoulder-key substitute for the first board. Pure event adapter: face-key chords produce virtual
# SHIFT/LIVE edges before the regular Controls state machine sees them. The real GP1/GP0 edges still pass through.
CHORD_MS = 100      # how long a chord key waits for its partner. Real chords on the first box: 10 to 29 ms apart
CHORDS = {frozenset(("SOUND", "PATTERN")): "SHIFT", frozenset(("STEP", "MUTE")): "LIVE"}
CHORD_KEYS = frozenset(("SOUND", "PATTERN", "STEP", "MUTE"))


class SoftShoulders:
    def __init__(self):
        self.pending = None                 # a first key-down, held briefly to see if its partner arrives
        self.suppressed = set()             # chord keys whose releases must not reach Controls
        self.layer = None                   # virtual SHIFT or LIVE, latched until its chord is repeated

    def reset(self):
        self.pending = None
        self.suppressed.clear()
        self.layer = None

    def _toggle(self, target, at):
        out = []
        if self.layer:
            out.append(("key", self.layer, False, at))
            out.append(("soft", self.layer, False, at))
        if self.layer == target:
            self.layer = None
        elif self.layer == "SHIFT" and target == "LIVE":
            # SHIFT + LIVE is undo, a one-shot job; keep SHIFT latched.
            out = [("key", "LIVE", True, at), ("key", "LIVE", False, at)]
        else:
            self.layer = target
            out.append(("key", target, True, at))
            out.append(("soft", target, True, at))
        return out

    def feed(self, events, now, locked=False):
        """Return events in time order, delaying only the four chord keys by at most CHORD_MS."""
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
            if self.pending and at - self.pending[3] >= CHORD_MS:
                out.append(self.pending)
                self.pending = None
            if ev[0] != "key" or ev[1] not in CHORD_KEYS:
                if self.pending:
                    out.append(self.pending)
                    self.pending = None
                out.append(ev)
                continue
            name, down = ev[1], ev[2]
            if not down and name in self.suppressed:
                self.suppressed.discard(name)
                continue
            if down and self.pending:
                first = self.pending
                self.pending = None
                target = CHORDS.get(frozenset((first[1], name)))
                if target:
                    self.suppressed.update((first[1], name))
                    out.extend(self._toggle(target, at))
                    continue
                out.append(first)
            if down:
                self.pending = ev
            elif self.pending and self.pending[1] == name:
                out.extend((self.pending, ev))
                self.pending = None
            else:
                out.append(ev)
        if self.pending and now - self.pending[3] >= CHORD_MS:
            out.append(self.pending)
            self.pending = None
        return out
