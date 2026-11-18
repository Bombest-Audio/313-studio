# A roll: pads held down with LIVE while the beat plays repeat on every step. Pure Python.
# This only remembers when each pad was held: from when, until when. The engine asks it once per step what to
# play (docs/box-ux.md A3), plays those sounds and records them.
#
# Why times and not just "is it down": the loop can be late. Presses and releases then wait in the hardware's
# queue, each stamped with the time it really happened, and are all handled before the steps that came due
# meanwhile. So each step is judged by the time it was meant to play, against the times the pad was held.
HOLD_MS = 200                # a pad must be down this long before it rolls, so a normal tap stays one hit


class Roll:
    def __init__(self):
        self._holds = []         # [pad, sound, time it went down, time it came up or None], oldest first

    def press(self, pad, sound, now):
        self._holds.append([pad, sound, now, None])

    def release(self, pad, now):
        """The pad came up: its hold that is still open ends now."""
        for hold in self._holds:
            if hold[0] == pad and hold[3] is None:
                hold[3] = now

    def release_all(self, now):
        """LIVE came up: every hold ends now, unless its pad had already come up earlier."""
        for hold in self._holds:
            if hold[3] is None or hold[3] > now:
                hold[3] = now

    def clear(self):
        """Forget every pad at once (the beat stopped, or the box was locked)."""
        self._holds = []

    def due(self, when, already):
        """The sounds to play and record on the step that was meant to play at `when`. Steps must be asked about
        in time order. `already` holds the sounds this step plays anyway (they are on in the pattern), so the beat
        plays those and a roll never doubles them."""
        out = []
        keep = []
        for hold in self._holds:
            sound, since, until = hold[1], hold[2], hold[3]
            if until is not None and until <= when:
                continue                             # over before this step: no later step needs it either
            keep.append(hold)
            if when - since >= HOLD_MS and sound not in already and sound not in out:
                out.append(sound)
        self._holds = keep
        return out
