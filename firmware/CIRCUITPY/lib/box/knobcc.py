# Knobs as MIDI controllers: which knobs moved since the last look, and the 0-127 value each one now sends.
# Pure Python. The engine asks 50 times a second and sends one MIDI message per change (project.json midi.knob_cc).
# (Not called "midi.py": box.midi is the object teams use, and a module with that name would replace it.)
TOP = 127                    # a MIDI controller value runs from 0 to 127


class KnobCC:
    def __init__(self):
        self._last = None    # the value each knob last had, or None before the first reading
        self._retry = set()  # knobs whose last message did not go out: reported again, though they did not move
        self.fresh = []      # the knobs that really moved in the last changes() call, retries left out

    def changes(self, positions):
        """positions: each knob from 0.0 to 1.0. Returns [(knob index, value 0-127)] for the knobs whose value
        changed. The first reading is only remembered, so switching on never sends where the knobs happen to sit."""
        values = [int(round(max(0.0, min(1.0, p)) * TOP)) for p in positions]
        self.fresh = []
        if self._last is None:
            self._last = values
            return []
        self.fresh = [i for i, v in enumerate(values) if v != self._last[i]]
        out = [(i, v) for i, v in enumerate(values) if i in self.fresh or i in self._retry]
        self._retry = set()
        self._last = values
        return out

    def forget(self, i):
        """Knob i's last message did not go out. Forget its value, so the next look reports it again."""
        self._retry.add(i)
