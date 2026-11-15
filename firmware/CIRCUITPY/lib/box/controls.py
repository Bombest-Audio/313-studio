# What the 8 keys do in the beat machine. Pure state machine: events in, actions out; the engine performs them.
# SOUND, PATTERN, TEMPO, STEP, MUTE latch (tap in, tap out). PLAY toggles the beat. SHIFT and LIVE are held.
#   SOUND   then a pad: that pad's sound becomes the selected one (knobs edit it); mode ends
#   PATTERN then a pad: switch to pattern 1-16; mode ends
#   TEMPO   tap any pad in time to set the BPM; TEMPO again ends it
#   STEP    pads are the 16 steps of the selected sound; STEP again ends it
#   MUTE    a pad silences / un-silences its sound in the beat; MUTE again ends it
#   Demo lock (project.demo_lock): only pads and PLAY work, so a demo can't be changed by accident
#   LIVE    held: pads play and are recorded into the pattern at the nearest step (only while the beat plays)
# SHIFT held changes what some keys do:
#   SHIFT + PLAY     save the live project to the box
#   SHIFT + STEP     clear the selected sound from the pattern
#   SHIFT + PATTERN  copy this pattern into a new one and switch to it
#   SHIFT + MUTE     un-mute every sound
# The knobs have three jobs (knob_layer): their project.json mapping; in TEMPO mode TONE sets the BPM and DECAY
# the swing; with SHIFT held TONE bends the selected sound's pitch, DECAY sets its level and FX the box volume.
from .project import PAD_COUNT, TEMPO_MIN, TEMPO_MAX, SWING_MAX, clamp

LATCHING = ("SOUND", "PATTERN", "TEMPO", "STEP", "MUTE")
SHIFT_KEYS = {"STEP": "clear_sound", "PATTERN": "copy_pattern", "MUTE": "unmute_all"}
TAP_RESET_MS = 2000          # TEMPO taps further apart than this start a new count
BEND_SEMITONES = 24          # SHIFT + TONE: a full turn of the knob is two octaves of pitch
# Fixed knob jobs per layer, in knob order TONE, DECAY, FX. None = use the project's own mapping for that knob.
KNOB_LAYERS = {
    "tempo": ({"target": "beat.tempo", "min": TEMPO_MIN, "max": TEMPO_MAX},
              {"target": "beat.swing", "min": 0, "max": SWING_MAX},
              None),
    "shift": ({"target": "selected.pitch", "bend": BEND_SEMITONES},
              {"target": "selected.volume", "min": 0, "max": 1},
              {"target": "volume", "min": 0, "max": 1}),
}


class Controls:
    def __init__(self):
        self.mode = None
        self.shift = False
        self.live = False
        self.selected_pad = 0
        self.muted = set()        # sound names
        self.locked = False       # demo lock: pads play and PLAY works, nothing else changes the box
        self._taps = []

    # `now` is the time in whole ms (see sequencer.py); only tap tempo uses it.
    def key_down(self, name, now):
        if self.locked and name != "PLAY":
            return []
        if name == "SHIFT":
            self.shift = True
            return [("shift", True)]
        if name == "LIVE":
            self.live = True
            return [("live", True)]
        if name == "PLAY":
            return [("transport",)]
        if self.shift and name in SHIFT_KEYS:
            if name == "MUTE":
                self.muted.clear()
            return [(SHIFT_KEYS[name],)]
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

    def knob_layer(self):
        """What the knobs do right now: "tempo" (TEMPO mode), "shift" (SHIFT held) or "normal" (project mapping)."""
        if self.mode == "TEMPO":
            return "tempo"
        if self.shift:
            return "shift"
        return "normal"

    def knob_spec(self, i, project_knobs, names=("tone", "decay", "fx")):
        """The mapping knob i uses in the current layer."""
        fixed = KNOB_LAYERS.get(self.knob_layer())
        if fixed and fixed[i] is not None:
            return fixed[i]
        return project_knobs[names[i]]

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
        if self.live and sound and not self.locked:
            out.append(("record", sound))
        return out

    def _tap(self, now):
        if self._taps and now - self._taps[-1] > TAP_RESET_MS:
            self._taps = []
        self._taps.append(now)
        self._taps = self._taps[-5:]
        if len(self._taps) < 3:
            return None
        gaps = [b - a for a, b in zip(self._taps, self._taps[1:])]
        avg = sum(gaps) / len(gaps)
        return clamp(int(round(60000.0 / avg)), TEMPO_MIN, TEMPO_MAX) if avg > 0 else None
