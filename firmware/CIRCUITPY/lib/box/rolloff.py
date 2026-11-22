# The roll-off rule: a thumb that lands on a pad often brushes the pad next to it. So a second pad in the same thumb
# half, pressed within a few ms of the first while the first is still down, is ignored (P5 firmware rule).
# Pure Python: the real hardware (hw.py) and the pretend one (sim/fake_hardware.py) both use it.


class RollOff:
    def __init__(self, left, right, ms):
        """left, right: the pad numbers under each thumb. ms: how long after a press its neighbours are ignored."""
        self.on = True                 # the hands check switches it off: there, a second pad answering is a fault
        self._halves = (left, right)
        self._ms = ms
        self._last_hit = {}            # pad -> when it was last pressed (and counted)

    def brushed(self, n, at, pressed):
        """Is this press of pad n at time `at` only a brush? pressed: the pads that are down now.
        A press that counts is remembered, so it can shade its own neighbours in turn."""
        if self.on:
            half = self._halves[0] if n in self._halves[0] else self._halves[1]
            for other in half:
                if other != n and other in pressed and at - self._last_hit.get(other, -self._ms) < self._ms:
                    return True
        self._last_hit[n] = at
        return False
