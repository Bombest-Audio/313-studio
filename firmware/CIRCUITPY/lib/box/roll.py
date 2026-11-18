# A roll: pads held down with LIVE while the beat plays repeat on every step. Pure Python.
# This only remembers which pads are down and since when. The engine asks it once per step what to play
# (docs/box-ux.md A3), plays those sounds and records them.
HOLD_MS = 200                # a pad must be down this long before it rolls, so a normal tap stays one hit


class Roll:
    def __init__(self):
        self._down = {}          # pad number -> (sound name, time it went down)

    def press(self, pad, sound, now):
        self._down[pad] = (sound, now)

    def release(self, pad):
        self._down.pop(pad, None)

    def clear(self):
        self._down = {}

    def due(self, now, already):
        """The sounds to play and record on the step that was meant to play at `now`. `already` holds the sounds this step
        plays anyway (they are on in the pattern), so the beat plays those and a roll never doubles them."""
        out = []
        for sound, since in self._down.values():
            if now - since >= HOLD_MS and sound not in already and sound not in out:
                out.append(sound)
        return out
