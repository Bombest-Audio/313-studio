# The objects a team's my_box.py talks to: box.sounds, box.pads, box.knobs, box.motion, box.hand, box.screen,
# box.midi, box.addons. Each one forwards to the running engine (set in bind()). Without an engine (tests, the
# app's code checker) they keep their values and do nothing, so importing my_box.py never needs hardware.
# Documented for students in docs/box-api.md; keep the two in step (that page is also Gemini's cheat sheet).

from .project import PAD_COUNT, need_number
from .validate import is_index

_engine = None


def bind(engine):
    global _engine
    _engine = engine


# friendly attribute name -> (project key, multiplier from friendly units to project units, an example value)
_SOUND_ATTRS = {
    "pitch": ("pitch", 1, "220"),           # Hz
    "decay": ("decay_ms", 1000, "0.5"),     # seconds in Python, ms in project.json
    "attack": ("attack_ms", 1000, "0.01"),
    "tone": ("tone_hz", 1, "2000"),         # Hz, 0 = filter off
    "volume": ("volume", 1, "0.8"),         # 0.0-1.0
    "fx": ("fx", 1, "0.5"),                 # effect send 0.0-1.0
}


def _sound_property(attr):
    # Plain properties rather than __setattr__ magic: CircuitPython builds don't all support __setattr__.
    key, mult, example = _SOUND_ATTRS[attr]

    def get(self):
        data = _engine.project["sounds"][self.name] if _engine else {}
        return (data.get(key) or 0) / mult

    def put(self, value):
        need_number(attr, value, example)      # checked before the multiply: "x" * 1000 is a long string, not an error
        if _engine:
            _engine.set_sound(self.name, key, value * mult)
    return property(get, put)


class Sound:
    def __init__(self, name):
        self.name = name

    pitch = _sound_property("pitch")
    decay = _sound_property("decay")
    attack = _sound_property("attack")
    tone = _sound_property("tone")
    volume = _sound_property("volume")
    fx = _sound_property("fx")

    def __getattr__(self, attr):      # only called for names that don't exist: a friendly typo message
        raise AttributeError("a sound has no setting called %s. Try one of: %s" % (attr, ", ".join(_SOUND_ATTRS)))

    def play(self):
        if _engine:
            _engine.play_sound(self.name)


class Sounds:
    def __getitem__(self, name):
        if _engine and name not in _engine.project["sounds"]:
            raise KeyError("no sound called %r. Your sounds: %s" % (name, ", ".join(_engine.project["sounds"])))
        return Sound(name)

    def names(self):
        return list(_engine.project["sounds"]) if _engine else []

    def __contains__(self, name):
        return bool(_engine) and name in _engine.project["sounds"]


class Pads:
    def sound(self, n):
        """Name of the sound pad n (0-15) plays, or None."""
        return _engine.project["pads"][n] if _engine else None

    def assign(self, n, sound_name):
        if not is_index(n) or not 0 <= n < PAD_COUNT:
            raise ValueError("pads are numbered 0 to %d. It got %r." % (PAD_COUNT - 1, n))
        if _engine and not _engine.assign_pad(n, sound_name):
            raise ValueError("no sound called %r. Your sounds: %s" % (sound_name, ", ".join(_engine.project["sounds"])))

    def pressed(self, n):
        return _engine.hw.pad_pressed(n) if _engine else False


class Knobs:
    """TONE, DECAY and FX as 0.0-1.0."""

    @property
    def tone(self):
        return _engine.hw.knob(0) if _engine else 0.0

    @property
    def decay(self):
        return _engine.hw.knob(1) if _engine else 0.0

    @property
    def fx(self):
        return _engine.hw.knob(2) if _engine else 0.0


class Motion:
    def tilt_x(self):
        """-1.0 (tilted left) to 1.0 (tilted right)."""
        return _engine.hw.tilt()[0] if _engine else 0.0

    def tilt_y(self):
        """-1.0 (tilted back, towards you) to 1.0 (tilted forward)."""
        return _engine.hw.tilt()[1] if _engine else 0.0

    def shaking(self):
        return _engine.hw.shaking() if _engine else False


class Hand:
    def distance(self):
        """0.0 (nothing there) to 1.0 (hand right on the window)."""
        return _engine.hw.proximity() if _engine else 0.0

    def light(self):
        """Room light, 0.0 (dark) to 1.0 (bright)."""
        return _engine.hw.light() if _engine else 0.0

    def colour(self):
        """(r, g, b), each 0.0-1.0, of whatever is held over the window."""
        return _engine.hw.colour() if _engine else (0.0, 0.0, 0.0)

    color = colour


class Screen:
    def text(self, message, seconds=1.5):
        """Show a short message (about 10 characters fit in big type) for a moment."""
        seconds = max(0, need_number("seconds", seconds, "1.5"))
        if _engine:
            _engine.screen_text(str(message), seconds)

    def number(self, value, label="", seconds=1.5):
        seconds = max(0, need_number("seconds", seconds, "1.5"))
        if _engine:
            _engine.screen_text(("%s %s" % (label, value)).strip(), seconds)

    def clear(self):
        if _engine:
            _engine.screen_text("", 0)


class Midi:
    """Sends on the channel set in the app under Controls, then MIDI (project.json midi.channel)."""
    def _send(self, status, a, b):
        if _engine:
            _engine.send_midi(status, int(a), int(b))

    def note_on(self, note, velocity=100):
        self._send(0x90, note, velocity)

    def note_off(self, note):
        self._send(0x80, note, 0)

    def cc(self, number, value):
        self._send(0xB0, number, value)


class Addons:
    """Plug-in sensors found on the STEMMA QT port, by name: box.addons["touch"], ["distance"], ["weather"],
    ["gamepad"], ["heart"], ["nfc"]. Each is a small driver from addonread.py, e.g. box.addons["touch"].touched()."""

    def __getitem__(self, name):
        found = _engine.hw.addons if _engine else {}
        if name not in found:
            raise KeyError("no %r add-on plugged in. Found: %s" % (name, ", ".join(found) or "none"))
        return found[name]

    def __contains__(self, name):
        return bool(_engine) and name in _engine.hw.addons

    def names(self):
        return list(_engine.hw.addons) if _engine else []
