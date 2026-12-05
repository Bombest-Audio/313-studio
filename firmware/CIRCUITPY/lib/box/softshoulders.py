# Temporary shoulder-key substitute for boxes without shoulder switches. Pure event adapter: face-key chords produce
# virtual SHIFT/LIVE edges before the regular Controls state machine sees them. The first real GP1/GP0 key-down marks
# the box as fitted: from then on every event passes straight through and the chords do nothing (docs/box-ux.md).
CHORD_MS = 100      # how long a chord key waits for its partner. Real chords on the first box: 10 to 29 ms apart
CHORDS = {frozenset(("SOUND", "PATTERN")): "SHIFT", frozenset(("STEP", "MUTE")): "LIVE"}
CHORD_KEYS = frozenset(("SOUND", "PATTERN", "STEP", "MUTE"))


class SoftShoulders:
    def __init__(self, fitted=False, on_fitted=None):
        """fitted: this box is known to have real shoulder switches, so the chords are off from the start.
        on_fitted: called once, with no arguments, when a real switch is first pressed (the engine remembers it)."""
        self.fitted = fitted
        self.on_fitted = on_fitted
        self.pending = None                 # a first key-down, held briefly to see if its partner arrives
        self.held_back = []                 # with SHIFT on: events that came while a key was pending (see feed)
        self.suppressed = set()             # chord keys whose releases must not reach Controls
        self.layer = None                   # virtual SHIFT or LIVE, latched until its chord is repeated

    def reset(self):
        """Lock or lost input: every key is up for the controls. A box that has switches still has them."""
        self.pending = None
        self.held_back = []
        self.suppressed.clear()
        self.layer = None

    def _toggle(self, target, at):
        out = []
        if self.layer:
            out.append(("key", self.layer, False, at))
            out.append(("soft", self.layer, False, at))
        if self.layer == target:
            self.layer = None
        elif target == "LIVE" and self.layer == "SHIFT":
            # SHIFT + LIVE is undo, a one-shot job; the SHIFT latch stays on.
            out = [("key", "LIVE", True, at), ("key", "LIVE", False, at)]
        else:
            self.layer = target
            out.append(("key", target, True, at))
            out.append(("soft", target, True, at))
        return out

    def _fit(self, ev, out, now):
        """A real SHIFT or LIVE went down: this box has switches. Whatever waited goes on in order, and a latched
        layer is let go (the screen is told), so the controls never keep a SHIFT or LIVE nobody holds. If the
        latch is the switch just pressed, the controls already see it down, so its down edge is not sent twice.
        Returns True when ev itself should still go on."""
        self.fitted = True
        if self.pending:
            self._release_pending(out)
        out.extend(self.held_back)
        self.held_back = []
        at = ev[3] if len(ev) > 3 else now
        layer, self.layer = self.layer, None
        send = True
        if layer:
            if layer == ev[1]:
                send = False
            else:
                out.append(("key", layer, False, at))
            out.append(("soft", layer, False, at))
        if self.on_fitted:
            self.on_fitted()
        return send

    def _release_pending(self, out):
        """The waiting key turned out not to be a chord: it goes on, then whatever was held back behind it."""
        out.append(self.pending)
        out.extend(self.held_back)
        self.pending = None
        self.held_back = []

    def feed(self, events, now, locked=False):
        """Return events in time order, delaying only the four chord keys by at most CHORD_MS. With SHIFT on, a
        pad or key that comes while a chord key waits is held back with it, so the chord can still be the chord
        (SHIFT off) and not two SHIFT jobs (reset, copy). With SHIFT off nothing else waits: pads stay instant.
        Once fitted, nothing waits and no chord does anything."""
        out = []
        if locked:
            self.reset()
            if not self.fitted:
                for ev in events:
                    if _real_down(ev):
                        self._fit(ev, [], now)
                        break
            return events
        for ev in events:
            if self.fitted:
                # Real switches: no chords. Only the release of a chord key whose press was eaten before fitting
                # is dropped, as the controls never saw that key go down.
                if ev[0] == "key" and not ev[2] and ev[1] in self.suppressed:
                    self.suppressed.discard(ev[1])
                    continue
                out.append(ev)
                continue
            if _real_down(ev):
                if self._fit(ev, out, now):
                    out.append(ev)
                continue
            if ev[0] == "key" and ev[1] == self.layer:
                continue                        # a stray release of the latched layer's switch: the latch holds it
            if ev[0] == "lost_input":
                # Presses were dropped, maybe the partner of a waiting key. The waiting key is dropped too: with
                # SHIFT on it could clear, copy or reset something nobody meant. The engine lets every key go next.
                self.reset()
                out.append(ev)
                continue
            at = ev[3] if len(ev) > 3 else now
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


def _real_down(ev):
    return ev[0] == "key" and ev[2] and ev[1] in ("SHIFT", "LIVE")
