# Reading and writing one setting by its path ("sounds.kick.tone_hz", "beat.tempo", "volume", "fx.echo.mix"...).
# Pure Python. Most settings live in the project dict. Tempo, swing and the patterns live in the beat, and a change
# to the volume or an effect also has to reach the hardware. This is the one place that knows which is which, so
# knobs, tilt, the hand sensor and the app (docs/live-link.md "set") all change settings the same way.
from . import mapping
from . import notes as notesmod
from . import project as projectmod
from . import validate


# The effect settings team code can change (box.effects), with their ranges: the ones project.check_fx allows, except
# the echo. At a mix of 0.5 the echo is as loud as the sound. Above that Echo.c turns the sound itself down, and at 1
# a pad is silent until its echo comes.
FX_RANGES = {"fx.drive": (0, 1), "fx.crush": (0, 1), "fx.echo.mix": (0, 0.5), "fx.echo.feedback": (0, 0.95),
             "fx.echo.time_ms": (20, 500)}
REPEATS = 0.4                 # the echo's repeats when nothing says how many
CACHE_MAX = 48                # most results a memo keeps. When it fills it is emptied, so it can't grow without limit


def _is_note(sound):
    """A sound the synth makes and you can hear: not a recording, not a silent label."""
    return bool(sound) and sound["wave"] != "clip" and sound["volume"] > 0


def clamp_swing(value):
    return max(0.0, min(projectmod.SWING_MAX, value))


class Settings:
    def __init__(self, project, beat, hw, selected_sound):
        """selected_sound: a function that returns the selected pad's sound name (or None), for "selected.*" targets."""
        self.project = project
        self.beat = beat
        self.hw = hw
        self.selected_sound = selected_sound
        self.parked = None            # the repeats team code turned off with the echo (box.effects): they come back with it
        fx = project.get("fx") if isinstance(project, dict) else None
        echo = fx.get("echo") if isinstance(fx, dict) else None
        if isinstance(echo, dict) and echo.get("mix") == mapping.ECHO_QUIET and echo.get("feedback") == 0:
            self.parked = REPEATS     # saved while it was off
        self._paths = {}              # (target, selected sound) -> path. The screen asks for the same few again and again
        self.kit = None               # the loaded drum kit's voices (the engine sets it), so a drum name is checked

    def path(self, target):
        """The concrete path a mapping target means right now, or None ("none", or nothing selected)."""
        if not isinstance(target, str):
            return None
        key = (target, self.selected_sound())
        if key in self._paths:
            return self._paths[key]
        if len(self._paths) >= CACHE_MAX:
            self._paths.clear()
        path = self._paths[key] = mapping.resolve(target, key[1])
        return path

    def get(self, path):
        """The current value of a numeric setting, or None if there is no such number."""
        if path == "beat.tempo":
            return self.beat.tempo
        if path == "beat.swing":
            return self.beat.swing
        if path.startswith("all."):
            return self._all_value(path[4:])
        node = self.project
        for part in path.split("."):
            if not isinstance(node, dict) or part not in node:
                return None
            node = node[part]
        return node if isinstance(node, (int, float)) else None

    def _all_value(self, param):
        """What an "all." target reads: the selected sound if it is a note, else the first pad's that is (pads, because
        a dict has no order on the box). None if no pad plays a note."""
        sounds = self.project["sounds"]
        picked = sounds.get(self.selected_sound())
        if _is_note(picked):
            return picked[param]
        for name in self.project["pads"]:
            if _is_note(sounds.get(name)):
                return sounds[name][param]
        return None

    def apply(self, target, value):
        """A knob or a sensor drives a mapping target (docs/project-format.md) to a value."""
        path = self.path(target)
        if not path:
            return
        if path == "beat.tempo":
            self.beat.tempo = value
        elif path == "beat.swing":
            self.beat.swing = clamp_swing(value)
        elif path.startswith("all."):
            for sound in self.project["sounds"].values():
                if sound["wave"] != "clip":
                    sound[path[4:]] = value
        else:
            projectmod.set_path(self.project, path, value)
            self._sync_note(path, value)
            self._unpark(path, value)
            self._tell_hardware(path, value)

    def set(self, path, value):
        """The app sets a path. Returns an error string, or None when it worked.
        The value is checked first (validate.py), so a wrong kind of value is refused and nothing changes."""
        if isinstance(path, str) and path.split(".")[0] == "beat":
            return self._set_beat(path, value)
        err, stored = validate.checked_value(self.project, path, value, self.kit)
        if err:
            return err
        err = projectmod.set_path(self.project, path, stored)
        if not err:
            self._sync_note(path, stored)
            self._unpark(path, stored)
            self._tell_hardware(path, stored)
        return err

    def set_fx(self, values):
        """Team code sets effects: {path: number}, for the paths in FX_RANGES. Numbers are pulled into range. The
        hardware is told once, and only if something changed. Returns the paths that changed."""
        changed = []
        for path, value in values.items():
            lo, hi = FX_RANGES[path]
            value = projectmod.clamp(value, lo, hi)
            if value != self.get(path):
                projectmod.set_path(self.project, path, value)
                changed.append(path)
        if changed:
            self.apply_fx()
        return changed

    def apply_fx(self):
        """Send every effect setting to the hardware."""
        fx = self.project["fx"]
        echo = fx["echo"]
        self.hw.set_echo(mix=echo["mix"], time_ms=echo["time_ms"], feedback=echo["feedback"])
        self.hw.set_dirt(drive=fx["drive"], crush=fx["crush"])

    def _sync_note(self, path, value):
        """A sound's note and pitch say the same thing: a note sets the pitch, a pitch in Hz clears the note."""
        parts = path.split(".")
        if len(parts) != 3 or parts[0] != "sounds" or parts[1] not in self.project["sounds"]:
            return
        sound = self.project["sounds"][parts[1]]
        if parts[2] == "pitch":
            sound["note"] = None
        elif parts[2] == "note" and isinstance(value, str):
            sound["pitch"] = notesmod.hz(value)          # validate.py has read it already
            sound["note"] = notesmod.name(value)

    def _unpark(self, path, value):
        """A knob or the app changed an echo setting. Raising the echo brings back the repeats code turned off with it."""
        if self.parked is None:
            return
        if path == "fx.echo.mix" and value > mapping.ECHO_QUIET:
            projectmod.set_path(self.project, "fx.echo.feedback", self.parked)
            self.parked = None
        elif path == "fx.echo.feedback":
            self.parked = None

    def _tell_hardware(self, path, value):
        if path == "volume":
            self.hw.set_volume(value)
        elif path.startswith("fx."):
            self.apply_fx()

    def _set_beat(self, path, value):
        beat = self.beat
        err, value = validate.beat_value(path, value, beat, self.project["sounds"])
        if err:
            return err
        if path == "beat.tempo":
            beat.tempo = value
        elif path == "beat.swing":
            beat.swing = clamp_swing(float(value))
        elif path == "beat.current":
            beat.select(value)
        elif path == "beat.chain":
            beat.set_chain(value)
        else:                                   # beat.patterns.<i>.<sound> = "x...x..."
            parts = path.split(".")
            i, sound = int(parts[2]), parts[3]
            while len(beat.patterns) <= i:
                beat.patterns.append({})
            row = projectmod.normalize_pattern({sound: value}, [sound], [], path)
            beat.patterns[i][sound] = row.get(sound, "." * projectmod.STEPS)
        return None
