# Reading and writing one setting by its path ("sounds.kick.tone_hz", "beat.tempo", "volume", "fx.echo.mix"...).
# Pure Python. Most settings live in the project dict. Tempo, swing and the patterns live in the beat, and a change
# to the volume or an effect also has to reach the hardware. This is the one place that knows which is which, so
# knobs, tilt, the hand sensor and the app (docs/live-link.md "set") all change settings the same way.
from . import mapping
from . import project as projectmod
from . import validate


CACHE_MAX = 48                # most results a memo keeps. When it fills it is emptied, so it can't grow without limit


def clamp_swing(value):
    return max(0.0, min(projectmod.SWING_MAX, value))


class Settings:
    def __init__(self, project, beat, hw, selected_sound):
        """selected_sound: a function that returns the selected pad's sound name (or None), for "selected.*" targets."""
        self.project = project
        self.beat = beat
        self.hw = hw
        self.selected_sound = selected_sound
        self._paths = {}              # (target, selected sound) -> path. The screen asks for the same few again and again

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
        node = self.project
        for part in path.split("."):
            if not isinstance(node, dict) or part not in node:
                return None
            node = node[part]
        return node if isinstance(node, (int, float)) else None

    def apply(self, target, value):
        """A knob or a sensor drives a mapping target (docs/project-format.md) to a value."""
        path = self.path(target)
        if not path:
            return
        if path == "beat.tempo":
            self.beat.tempo = value
        elif path == "beat.swing":
            self.beat.swing = clamp_swing(value)
        else:
            projectmod.set_path(self.project, path, value)
            self._tell_hardware(path, value)

    def set(self, path, value):
        """The app sets a path. Returns an error string, or None when it worked.
        The value is checked first (validate.py), so a wrong kind of value is refused and nothing changes."""
        if isinstance(path, str) and path.split(".")[0] == "beat":
            return self._set_beat(path, value)
        err, stored = validate.checked_value(self.project, path, value)
        if err:
            return err
        err = projectmod.set_path(self.project, path, stored)
        if not err:
            self._tell_hardware(path, stored)
        return err

    def apply_fx(self):
        """Send every effect setting to the hardware."""
        fx = self.project["fx"]
        echo = fx["echo"]
        self.hw.set_echo(mix=echo["mix"], time_ms=echo["time_ms"], feedback=echo["feedback"])
        self.hw.set_dirt(drive=fx["drive"], crush=fx["crush"])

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
