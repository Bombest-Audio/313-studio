# A roll: pads held down with LIVE while the beat plays repeat on every step. Pure Python.
# This only remembers which pads are down, since when, and when they came up. The engine asks it once per step
# what to play (docs/box-ux.md A3), plays those sounds and records them.
HOLD_MS = 200                # a pad must be down this long before it rolls, so a normal tap stays one hit


class Roll:
    def __init__(self):
        self._pads = {}          # pad number -> [sound name, time it went down, time it came up or None]

    def press(self, pad, sound, now):
        self._pads[pad] = [sound, now, None]

    def release(self, pad, now):
        """The pad came up. It is kept until a step later than `now` is asked about: when the loop is late, the
        release is handled before the steps that were due while the pad was still down, and those must still roll."""
        if pad in self._pads:
            self._pads[pad][2] = now

    def release_all(self, now):
        """LIVE came up: every pad stops rolling, the same way as release()."""
        for entry in self._pads.values():
            if entry[2] is None:
                entry[2] = now

    def clear(self):
        """Forget every pad at once (the beat stopped, or the box was locked)."""
        self._pads = {}

    def due(self, when, already):
        """The sounds to play and record on the step that was meant to play at `when`. `already` holds the sounds
        this step plays anyway (they are on in the pattern), so the beat plays those and a roll never doubles them."""
        out = []
        for pad in list(self._pads):
            sound, since, until = self._pads[pad]
            if until is not None and until <= when:
                del self._pads[pad]                  # it came up before this step
            elif when - since >= HOLD_MS and sound not in already and sound not in out:
                out.append(sound)
        return out
