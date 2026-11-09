# What the 8 keys do in the beat machine. Pure state machine: events in, actions out; the engine performs them.
# SOUND, PATTERN, TEMPO, STEP, MUTE latch (tap in, tap out). PLAY toggles the beat. SHIFT and LIVE are held.
#   SOUND   then a pad: that pad's sound becomes the selected one (knobs edit it); mode ends
#   PATTERN then a pad: switch to pattern 1-16; mode ends
#   TEMPO   tap any pad in time to set the BPM; TEMPO again ends it
#   STEP    pads are the 16 steps of the selected sound; STEP again ends it
#   MUTE    a pad silences / un-silences its sound in the beat; MUTE again ends it
#   LIVE    held: pads play and are recorded into the pattern at the current step
from .project import PAD_COUNT, TEMPO_MIN, TEMPO_MAX, clamp

LATCHING = ("SOUND", "PATTERN", "TEMPO", "STEP", "MUTE")


class Controls:
    def __init__(self):
        self.mode = None
        self.shift = False
        self.live = False
        self.selected_pad = 0
        self.muted = set()        # sound names
        self._taps = []

    def key_down(self, name, now):
        if name == "SHIFT":
            self.shift = True
            return [("shift", True)]
        if name == "LIVE":
            self.live = True
            return [("live", True)]
        if name == "PLAY":
            return [("transport",)]
        if name in LATCHING:
            self.mode = None if self.mode == name else name
            self._taps = []
            return [("mode", self.mode)]
        return []

    def key_up(self, name, now):
        if name == "SHIFT":
            self.shift = False
            return [("shift", False)]
        if name == "LIVE":
            self.live = False
            return [("live", False)]
        return []

    def pad_down(self, n, pads, now):
        """pads: the project's pad -> sound name list (may hold None)."""
        if not 0 <= n < PAD_COUNT:
            return []
        sound = pads[n]
        mode = self.mode
        if mode == "SOUND":
            self.selected_pad = n
            self.mode = None
            return [("select_sound", n), ("play_pad", n), ("mode", None)]
        if mode == "PATTERN":
            self.mode = None
            return [("select_pattern", n), ("mode", None)]
        if mode == "STEP":
            target = pads[self.selected_pad]
            return [("toggle_step", target, n)] if target else []
        if mode == "MUTE":
            if sound is None:
                return []
            if sound in self.muted:
                self.muted.discard(sound)
            else:
                self.muted.add(sound)
            return [("mute", sound, sound in self.muted)]
        if mode == "TEMPO":
            bpm = self._tap(now)
            out = [("play_pad", n)]
            if bpm:
                out.append(("tempo", bpm))
            return out
        out = [("play_pad", n)]
        if self.live and sound:
            out.append(("record", sound))
        return out

    def _tap(self, now):
        if self._taps and now - self._taps[-1] > 2.0:
            self._taps = []
        self._taps.append(now)
        self._taps = self._taps[-5:]
        if len(self._taps) < 3:
            return None
        gaps = [b - a for a, b in zip(self._taps, self._taps[1:])]
        avg = sum(gaps) / len(gaps)
        return clamp(int(round(60.0 / avg)), TEMPO_MIN, TEMPO_MAX) if avg > 0 else None
