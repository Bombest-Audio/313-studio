# What the 8 keys do in the beat machine. Pure state machine: events in, actions out; the engine performs them.
# The full rules are in docs/box-ux.md. The short version:
#   SOUND, PATTERN, TEMPO, STEP, MUTE   tap to stay in the mode (tap again to leave), or hold, use the pads, let go
#   PATTERN held + two or more pads     a chain: those patterns play in that order, one bar each, round and round
#   PLAY                                start or stop the beat
#   LIVE (held)                         pads play and are recorded on the nearest step while the beat plays;
#                                       a pad that stays down repeats on every step (a roll)
#   SHIFT (held)                        the second job of every key (below), and pads pick a sound quietly
#   SHIFT + STEP    clear the selected sound     SHIFT + PATTERN  copy this pattern into a new one
#   SHIFT + MUTE    un-mute everything           SHIFT + SOUND    reset the selected sound to its saved recipe
#   SHIFT + TEMPO   reset tempo and swing        SHIFT + LIVE     undo (again = redo)
#   SHIFT + PLAY    held half a second: save to the box
#   Demo lock (project.demo_lock): pads and PLAY only, so a demo can't be changed by accident.
# The knobs have three jobs (knob_layer). Knob 3 (FX on the board) is the box volume, except with SHIFT held. Normal:
# knobs 1 and 2 run the project's own mapping. TEMPO mode: knob 1 sets the BPM and knob 2 the swing. SHIFT held: knob 1
# bends the selected sound's pitch, knob 2 sets its level and knob 3 runs the project's own knobs.fx mapping.
# Pad priority: LOCK > SHIFT > LIVE > mode > HOME.
from . import keymodel
from .project import PAD_COUNT, MAX_PATTERNS, TEMPO_MIN, TEMPO_MAX, SWING_MAX, clamp

LATCHING = keymodel.MODE_KEYS
SHIFT_JOBS = {"STEP": "clear_sound", "PATTERN": "copy_pattern", "MUTE": "unmute_all",
              "SOUND": "reset_sound", "TEMPO": "reset_tempo"}
SAVE_HOLD_MS = 500           # SHIFT + PLAY must be held this long to save
TAP_RESET_MS = 2000          # TEMPO taps further apart than this start a new count
TAP_KEEP = 5                 # the BPM is the average of the last few taps
MAX_CHAIN = 16               # the most bars a chain made on the box can hold
BEND_SEMITONES = 24          # SHIFT + TONE: a full turn of the knob is two octaves of pitch
KNOB_NAMES = ("tone", "decay", "fx")     # the knobs in order, as project.json names them
# Knob 3 as the box volume. follow_at_start: at power-on the volume takes the knob's position at once (pickup.py),
# so the knob reads as the volume; after that it catches like any knob, so letting go of SHIFT never jumps it.
VOLUME_KNOB = {"target": "volume", "min": 0, "max": 1, "follow_at_start": True}
# Fixed knob jobs per layer, in knob order TONE, DECAY, FX. None = use the project's own mapping for that knob.
KNOB_LAYERS = {
    "normal": (None, None, VOLUME_KNOB),
    "tempo": ({"target": "beat.tempo", "min": TEMPO_MIN, "max": TEMPO_MAX},
              {"target": "beat.swing", "min": 0, "max": SWING_MAX},
              VOLUME_KNOB),
    "shift": ({"target": "selected.pitch", "bend": BEND_SEMITONES},
              {"target": "selected.volume", "min": 0, "max": 1},
              None),
}


class Controls:
    def __init__(self):
        self.km = keymodel.KeyModel()
        self.selected_pad = 0
        self.muted = set()        # sound names
        self._locked = False      # demo lock: pads play and PLAY works, nothing else changes the box
        self._taps = []
        self._take = []           # the pattern pads tapped during this hold of PATTERN: two or more make a chain
        self._save_at = None      # when SHIFT + PLAY began, while it is being held
        self._save_done = False

    # ---------- state the engine and screen read ----------
    @property
    def mode(self):
        return self.km.mode

    @property
    def shift(self):
        return self.km.shift

    @property
    def live(self):
        return self.km.live

    @property
    def locked(self):
        return self._locked

    @locked.setter
    def locked(self, value):
        """Turning the lock on drops whatever the keys were doing, so the box never sits locked inside a mode."""
        self._locked = bool(value)
        if self._locked:
            self.all_keys_up()

    def all_keys_up(self):
        """Forget every key that was down and go back home: nothing held, no mode, no half-finished save or tap."""
        self.km.reset()
        self._taps = []
        self._save_at = None

    def note_used(self):
        """Something other than a pad took over (a knob catching): a held mode key is now a hold, not a tap."""
        self.km.note_used()

    def save_progress(self, now):
        """0..1 while SHIFT + PLAY is held and not yet saved, else None. The screen draws it as a fill bar."""
        if self._save_at is None or self._save_done:
            return None
        return min(1.0, (now - self._save_at) / SAVE_HOLD_MS)

    def tap_count(self):
        """Taps counted so far for the tempo (the TEMPO map's bottom row)."""
        return len(self._taps)

    def pad_fires(self):
        """Will a pad press now fire on_pad and MIDI? Ask before pad_down, since pad_down uses the same state."""
        return keymodel.pad_fires(self._locked, self.km.shift, self.km.live, self.km.mode)

    # ---------- keys ----------
    # `now` is the time in whole ms (see sequencer.py).
    def key_down(self, name, now):
        if self._locked:
            return [("transport",)] if name == "PLAY" else [("locked", name)]
        km = self.km
        if name == "SHIFT":
            km.shift_down(now)
            return [("shift", True)]
        if name == "LIVE":
            if km.shift:
                km.ignore_up("LIVE")
                km.note_used()
                return [("undo",)]
            km.live = True
            km.note_used()
            return [("live", True)]
        if name == "PLAY":
            if km.shift:
                self._save_at, self._save_done = now, False
                km.note_used()
                return [("toast", "HOLD TO SAVE")]
            return [("transport",)]
        if name not in LATCHING:
            return []
        if km.shift:
            km.ignore_up(name)
            km.note_used()
            if name == "MUTE":
                self.muted.clear()
            return [(SHIFT_JOBS[name],)]
        if km.live:
            km.ignore_up(name)
            return [("toast", "LET GO LIVE")]
        if name == "PATTERN":
            self._take = []                                  # each hold of PATTERN starts a new chain
        return self._mode_actions(km.mode_down(name, now))

    def key_up(self, name, now):
        km = self.km
        if name == "SHIFT":
            if not km.shift:
                return []
            km.shift_up()
            self._save_at = None
            return [("shift", False)]
        if name == "LIVE":
            if km.consume_up("LIVE") or not km.live:
                return []
            km.live = False
            return [("live", False)]
        if name == "PLAY":
            self._save_at = None
            return []
        if name not in LATCHING:
            return []
        return self._mode_actions(km.mode_up(name, now))

    def _mode_actions(self, changed):
        if not changed:
            return []
        self._taps = []
        return [("mode", self.km.mode)]

    def tick(self, now):
        """Time-based actions: SHIFT + PLAY held long enough saves."""
        if self._save_at is not None and not self._save_done and self.km.shift:
            if now - self._save_at >= SAVE_HOLD_MS:
                self._save_done = True
                return [("save",)]
        return []

    # ---------- knobs ----------
    def knob_layer(self):
        """What the knobs do right now: "shift" (SHIFT held), "tempo" (TEMPO mode) or "normal" (project mapping)."""
        if self.km.shift:
            return "shift"
        if self.km.mode == "TEMPO":
            return "tempo"
        return "normal"

    def knob_spec(self, i, project_knobs, names=KNOB_NAMES):
        """The mapping knob i uses in the current layer."""
        fixed = KNOB_LAYERS.get(self.knob_layer())
        if fixed and fixed[i] is not None:
            return fixed[i]
        return project_knobs[names[i]]

    # ---------- pads ----------
    def pad_down(self, n, pads, now, pattern_count=None):
        """pads: the project's pad -> sound name list (may hold None). pattern_count: how many patterns exist, so
        PATTERN can refuse a gap (None = no check)."""
        if not 0 <= n < PAD_COUNT:
            return []
        km = self.km
        sound = pads[n]
        km.note_used()                                       # any pad press makes a held mode key a hold
        if self._locked:
            return [("play_pad", n)]
        if km.shift:
            return self._pick(n, sound, play=False)
        if km.live:
            out = [("play_pad", n)]
            if sound:
                out.append(("record", sound, n))
            return out
        mode = km.mode
        if mode == "SOUND":
            return self._pick(n, sound, play=True)
        if mode == "PATTERN":
            return self._pattern_pad(n, pattern_count)
        if mode == "STEP":
            target = pads[self.selected_pad]
            return [("toggle_step", target, n)] if target else []
        if mode == "MUTE":
            if sound is None:
                return [("toast", "PAD %d EMPTY" % (n + 1))]
            if sound in self.muted:
                self.muted.discard(sound)
            else:
                self.muted.add(sound)
            return [("mute", sound, sound in self.muted)]
        if mode == "TEMPO":
            bpm = self._tap(now)
            out = [("play_pad", n)]
            out.append(("tempo", bpm) if bpm else ("toast", "TAP AGAIN"))
            return out
        return [("play_pad", n)]

    def _pick(self, n, sound, play):
        if sound is None:
            return [("toast", "PAD %d EMPTY" % (n + 1))]
        self.selected_pad = n
        return [("select", n), ("play_pad", n)] if play else [("select", n)]

    def _pattern_pad(self, n, count):
        if count is not None and n >= count:
            self._take = []                                  # a new pattern (or a gap) is never part of a chain
            if n == count and count < MAX_PATTERNS:
                return [("new_pattern", n)]
            return [("toast", "NO PAT %d" % (n + 1))]
        if self.km.held != "PATTERN":
            return [("select_pattern", n)]                   # PATTERN is latched: every tap is a plain pick
        if len(self._take) < MAX_CHAIN:
            self._take.append(n)
        if len(self._take) == 1:
            return [("select_pattern", n)]                   # one pad so far: a plain pick, which ends any chain
        return [("chain", tuple(self._take))]

    def _tap(self, now):
        """Tap tempo. Returns a BPM from the second tap on, averaged over the last few taps."""
        if self._taps and now - self._taps[-1] > TAP_RESET_MS:
            self._taps = []
        self._taps.append(now)
        self._taps = self._taps[-TAP_KEEP:]
        if len(self._taps) < 2:
            return None
        gaps = [b - a for a, b in zip(self._taps, self._taps[1:])]
        avg = sum(gaps) / len(gaps)
        return clamp(int(round(60000.0 / avg)), TEMPO_MIN, TEMPO_MAX) if avg > 0 else None
