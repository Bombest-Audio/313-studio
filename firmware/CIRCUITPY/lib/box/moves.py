# Tilt and the hand sensor's distance driving settings (docs/project-format.md "moves" and "hand"). Pure Python.
# Shakes, taps and swipes are one-off events and go through the engine; these two are read all the time.
from . import keymodel, mapping

AXES = ((0, "tilt_x"), (1, "tilt_y"))


class Moves:
    def __init__(self, controls, settings, hw):
        self._controls = controls
        self._settings = settings
        self._hw = hw
        self._smooth = [None, None]        # the smoothed tilt on each axis
        self._pitch_base = {}              # pitch path -> the pitch before tilt took over

    def forget(self, sound):
        """The sound was reset: tilt bends its pitch from the new value."""
        prefix = "sounds.%s." % sound
        for path in [p for p in self._pitch_base if p.startswith(prefix)]:
            del self._pitch_base[path]

    def update(self):
        self._tilt()
        self._hand_distance()

    def _tilt(self):
        c = self._controls
        moves = self._settings.project["moves"]
        if not keymodel.allowed("tilt", c.locked):
            return
        if moves.get("when", "live") != "always" and not c.live:
            return                                      # tilt moves work only while LIVE is held, unless set to always
        tilt = self._hw.tilt()
        for axis, name in AXES:
            spec = moves[name]
            target = spec.get("target", "none")
            if target == "none":
                continue
            self._smooth[axis] = mapping.smooth(self._smooth[axis], tilt[axis])
            value = mapping.tilt_value(self._smooth[axis], spec, self._base_pitch(target))
            self._settings.apply(target, value)

    def _base_pitch(self, target):
        """Tilt bends pitch in semitones around where it started. Returns that start pitch, or None for other targets."""
        path = self._settings.path(target)
        if not (path and path.endswith(".pitch")):
            return None
        sound = path.split(".")[1]
        return self._pitch_base.setdefault(path, self._settings.project["sounds"][sound]["pitch"])

    def _hand_distance(self):
        if not keymodel.allowed("hand", self._controls.locked):
            return
        spec = self._settings.project["hand"].get("distance", {})
        target = spec.get("target", "none")
        if target != "none":
            self._settings.apply(target, mapping.knob_value(self._hw.proximity(), spec))
