# The objects a team's my_box.py talks to: box.sounds, box.pads, box.knobs, box.motion, box.hand, box.screen,
# box.midi, box.addons, box.effects. Each one forwards to the running engine (set in bind()). Without an engine (tests, the
# app's code checker) they keep their values and do nothing, so importing my_box.py never needs hardware.
# Documented for students in docs/box-api.md; keep the two in step (that page is also the AI chat's cheat sheet).

from .mapping import ECHO_QUIET
from .notes import check_moves, hz as note_hz
from .project import PAD_COUNT, WAVES, clamp, need_number, preset_error
from .settings import FX_RANGES
from .validate import is_index
from . import voicing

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


def _no_setting(whose, attr, names):
    raise AttributeError("%s has no setting called %s. Try one of: %s" % (whose, attr, ", ".join(names)))


def _refused(owner, attr):
    """A property for a likely wrong name. Python lets code set any name on an object, and nothing would happen: this
    one says so, when it is read and when it is set."""
    def use(self, *value):
        owner(attr)
    return property(use, use)


def _no_sound_setting(attr):
    _no_setting("a sound", attr, list(_SOUND_ATTRS) + ["wave", "note"])


def _moves(moves):
    """Checks tweak()'s moves the way the engine will, so a typo is caught even with no box attached."""
    errors = []
    check_moves(moves, errors, "tweak")
    if errors:
        raise ValueError(errors[0])


# A name that is not a setting must not be stored quietly: box.sounds["kick"].cutoff = 800 used to do nothing and say
# nothing. __slots__ makes that line an AttributeError on a computer (the pretend box). CircuitPython ignores
# __slots__, so on a real box it stays as it was. Effects keeps a __dict__ for its own check (Effects.typo).
SLOTS = ()


SYNTH_WAVES = tuple(w for w in WAVES if w not in ("clip", "kit"))   # a recording or a kit drum is not a wave to pick


class Sound:
    __slots__ = ("name",)

    def __init__(self, name):
        self.name = name

    pitch = _sound_property("pitch")
    decay = _sound_property("decay")
    attack = _sound_property("attack")
    tone = _sound_property("tone")
    volume = _sound_property("volume")
    fx = _sound_property("fx")

    @property
    def wave(self):
        return _engine.project["sounds"][self.name]["wave"] if _engine else "sine"

    @wave.setter
    def wave(self, value):
        if value not in SYNTH_WAVES:
            raise ValueError("wave needs one of: %s. It got %r." % (", ".join(SYNTH_WAVES), value))
        if self.wave == "clip":
            raise ValueError("%s is a recording, so it has no wave to change" % self.name)
        if _engine:
            _engine.project["sounds"][self.name]["wave"] = value
            _engine.sounds_changed()

    waveform = _refused(_no_sound_setting, "waveform")
    frequency = _refused(_no_sound_setting, "frequency")
    level = _refused(_no_sound_setting, "level")
    tone_hz = _refused(_no_sound_setting, "tone_hz")          # the next three are what project.json calls them
    decay_ms = _refused(_no_sound_setting, "decay_ms")
    attack_ms = _refused(_no_sound_setting, "attack_ms")

    @property
    def note(self):
        """The note name it plays, like "C3", or None when its pitch was set in Hz."""
        return _engine.project["sounds"][self.name].get("note") if _engine else None

    @note.setter
    def note(self, value):
        """A note name ("C3", "F#2", "Bb4"; A4 is 440 Hz). A number is Hz, the same as .pitch."""
        if isinstance(value, (int, float)) and not isinstance(value, bool):
            self.pitch = value
            return
        if value is not None:
            note_hz(value)                         # a name it can't read raises here, with or without a box
        if _engine:
            _engine.set_note(self.name, value)

    def __getattr__(self, attr):      # only called for names that don't exist: a friendly typo message
        _no_sound_setting(attr)

    def play(self, note=None, up=None):
        """Play it once. play("E3") (or play(330), in Hz) plays that note and leaves the sound as it is. play(up=3)
        plays 3 semitones above its own note (down: up=-2). Different notes ring together, up to 4."""
        if up is not None:
            need_number("up", up, "3")
            base = _engine.project["sounds"][self.name]["pitch"] if _engine else 220
            pitch = base * 2 ** (up / 12.0)
        elif note is None:
            if _engine:
                _engine.play_sound(self.name)
            return
        else:
            pitch = note_hz(note)
        if _engine:
            _engine.play_sound(self.name, pitch)

    def stop(self):
        """Let go of its held notes (a hold sound fades out by its release), or stop a recording."""
        if _engine:
            _engine.stop_sound(self.name)

    def record(self):
        """Record 2 seconds from the box's mic into this sound, which has to be a recording. Everything on the box
        waits about 3 seconds. True if it heard something and saved it."""
        return _engine.record_sound(self.name) if _engine else False

    def erase(self):
        """Throw this sound's recording away."""
        if _engine:
            _engine.erase_sound(self.name)

    @property
    def recorded(self):
        """True if this sound has a recording to play."""
        return _engine.sound_recorded(self.name) if _engine else False

    @recorded.setter
    def recorded(self, value):
        raise AttributeError("recorded can only be read. Use .record() to record, or .erase() to empty it")

    def tweak(self, **moves):
        """Word knobs, each a step from -3 to 3: bright, punch, length, space, fat, grit, motion, octave, louder.
        Changes the sound as it is now."""
        _moves(moves)
        if _engine:
            _engine.tweak_sound(self.name, moves)


class Sounds:
    __slots__ = SLOTS

    def __getitem__(self, name):
        if _engine and name not in _engine.project["sounds"]:
            raise KeyError("no sound called %r. Your sounds: %s" % (name, ", ".join(_engine.project["sounds"])))
        return Sound(name)

    def names(self):
        return list(_engine.project["sounds"]) if _engine else []

    def make(self, name, like, note=None, **moves):
        """Make the sound called name (or remake it) from a preset: box.sounds.make("bass", like="pluck_bass",
        note="C2"). Moves can follow: bright=1. Put it on a pad with box.pads.assign. Returns the sound."""
        err = preset_error(like, "like")
        if err and _engine:
            raise ValueError(err)
        if note is not None:
            note_hz(note)
        if moves:
            _moves(moves)
        if _engine:
            _engine.make_sound(name, like, note, moves)
        return Sound(name)

    def __contains__(self, name):
        return bool(_engine) and name in _engine.project["sounds"]


class Music:
    """The project's key: box.music.key = "A minor" (or "C major", "D blues", "F# minor pentatonic").
    box.music.scale(3) is a list of the note names that fit, from the key note in octave 3 up one octave."""
    __slots__ = SLOTS

    _own = dict(voicing.MUSIC_DEFAULT)      # used when no box is running (tests, the code checker)

    def _data(self):
        return _engine.project.setdefault("music", dict(voicing.MUSIC_DEFAULT)) if _engine else self._own

    @property
    def key(self):
        return voicing.key_text(self._data())

    @key.setter
    def key(self, value):
        parsed = voicing.parse_key(value)
        if parsed is None:
            raise ValueError('key needs a note and a scale, like "A minor" or "C major". It got %r. Scales: %s'
                             % (value, ", ".join(voicing.SCALE_WORDS)))
        self._data().update(parsed)

    def scale(self, octave=3):
        need_number("octave", octave, "3")
        return voicing.scale_notes(self._data(), int(clamp(octave, 0, 7)))

    def __getattr__(self, attr):
        _no_setting("box.music", attr, ["key", "scale"])


class Pads:
    __slots__ = SLOTS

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
    """Knob 1, 2 and 3 from the left (TONE, DECAY and FX on the board) as 0.0-1.0."""

    __slots__ = SLOTS

    @property
    def tone(self):
        return _engine.hw.knob(0) if _engine else 0.0

    @property
    def decay(self):
        return _engine.hw.knob(1) if _engine else 0.0

    @property
    def fx(self):
        return _engine.hw.knob(2) if _engine else 0.0

    one, two, three = tone, decay, fx


class Motion:
    __slots__ = SLOTS

    def tilt_x(self):
        """-1.0 (tilted left) to 1.0 (tilted right)."""
        return _engine.hw.tilt()[0] if _engine else 0.0

    def tilt_y(self):
        """-1.0 (tilted back, towards you) to 1.0 (tilted forward)."""
        return _engine.hw.tilt()[1] if _engine else 0.0

    def shaking(self):
        return _engine.hw.shaking() if _engine else False


class Hand:
    __slots__ = SLOTS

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
    __slots__ = SLOTS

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


def _midi_value(what, value, example):
    """A MIDI number from team code: 0-127. Past either end it is pulled into range, like every other setting. Sent
    as it was, 128 went out as 0 (MIDI keeps only 7 bits), so a CC from a full knob or tilt jumped to the bottom."""
    return int(clamp(need_number(what, value, example), 0, 127))


class Midi:
    """Sends on the channel set in the app under Controls, then MIDI (project.json midi.channel)."""
    __slots__ = SLOTS

    def _send(self, status, a, b):
        if _engine:
            _engine.send_midi(status, a, b)

    def note_on(self, note, velocity=100):
        self._send(0x90, _midi_value("note", note, "60"), _midi_value("velocity", velocity, "100"))

    def note_off(self, note):
        self._send(0x80, _midi_value("note", note, "60"), 0)

    def cc(self, number, value):
        self._send(0xB0, _midi_value("cc number", number, "74"), _midi_value("cc value", value, "64"))


class Addons:
    __slots__ = SLOTS

    """Plug-in sensors found on the STEMMA QT port, by name: box.addons["touch"], ["distance"], ["weather"], ["nfc"]."""

    def __getitem__(self, name):
        found = _engine.hw.addons if _engine else {}
        if name not in found:
            raise KeyError("no %r add-on plugged in. Found: %s" % (name, ", ".join(found) or "none"))
        return found[name]

    def __contains__(self, name):
        return bool(_engine) and name in _engine.hw.addons

    def names(self):
        return list(_engine.hw.addons) if _engine else []


# box.effects name -> (project path, multiplier from friendly units to project units, an example value)
_EFFECTS = {
    "drive": ("fx.drive", 1, "0.5"),
    "lofi": ("fx.crush", 1, "0.4"),
    "echo": ("fx.echo.mix", 1, "0.3"),
    "repeats": ("fx.echo.feedback", 1, "0.4"),
    "time": ("fx.echo.time_ms", 1000, "0.25"),      # seconds in Python, ms in project.json
}


def _no_effect(attr):
    _no_setting("effects", attr, ["set"] + list(_EFFECTS))


def _effect_property(name):
    path, mult, _ = _EFFECTS[name]

    def get(self):
        value = _engine.settings.get(path) if _engine else 0
        return 0 if name == "echo" and value <= ECHO_QUIET else value / mult

    def put(self, value):
        self._change({name: value})
    return property(get, put)


class Effects:
    """Drive, lo-fi and echo on every sound the synth makes. A recording plays dry."""

    def __init__(self):
        self._repeats = 0.4           # what repeats goes back to when the echo comes back on

    drive = _effect_property("drive")
    lofi = _effect_property("lofi")
    echo = _effect_property("echo")
    time = _effect_property("time")

    @property
    def repeats(self):
        if not _engine:
            return 0
        return self._repeats if self._echo_off() else _engine.settings.get("fx.echo.feedback")

    @repeats.setter
    def repeats(self, value):
        self._change({"repeats": value})

    crush = _refused(_no_effect, "crush")                     # the first three are what project.json calls them
    feedback = _refused(_no_effect, "feedback")
    mix = _refused(_no_effect, "mix")
    delay = _refused(_no_effect, "delay")
    reverb = _refused(_no_effect, "reverb")
    distortion = _refused(_no_effect, "distortion")

    def __getattr__(self, attr):
        _no_effect(attr)

    def typo(self):
        """hooks.typo_check: code set a name that is not an effect, like box.effects.ehco = 0.5. Takes it off again and
        returns what to tell the team, or None."""
        names = self.__dict__
        if len(names) == 1:           # _repeats and nothing else
            return None
        wrong = [name for name in names if name != "_repeats"]
        if not wrong:                 # code deleted _repeats itself
            self._repeats = 0.4
            return None
        for name in wrong:
            delattr(self, name)
        try:
            _no_effect(wrong[0])
        except AttributeError as e:
            return "AttributeError: %s" % e

    @property
    def set(self):                    # a property, so that box.effects.set = 0.5 can't take its place
        return self._set

    @set.setter
    def set(self, value):
        raise AttributeError("box.effects.set needs brackets, like box.effects.set(echo=0.3)")

    def _set(self, drive=0, lofi=0, echo=0, repeats=0.4, time=None, **wrong):
        """Set them all at once. time None keeps the echo time as it is."""
        for name in wrong:
            _no_effect(name)
        values = {"drive": drive, "lofi": lofi, "echo": echo, "repeats": repeats}
        if time is not None:
            values["time"] = time
        self._change(values)

    def _echo_off(self):
        """True if team code turned the echo off: then the stored feedback of 0 is ours, and repeats wait here."""
        get = _engine.settings.get
        return get("fx.echo.mix") <= ECHO_QUIET and not get("fx.echo.feedback")

    def _change(self, values):
        for name in values:
            need_number(name, values[name], _EFFECTS[name][2])       # every one is checked before anything changes
        if not _engine:
            return
        fx = {}
        for name in values:
            path, mult, _ = _EFFECTS[name]
            fx[path] = round(values[name] * mult, 3)     # the box's short floats can make 0.45 s 449.9999 ms
        settings = _engine.settings
        off = self._echo_off()
        if not off:
            self._repeats = settings.get("fx.echo.feedback")
        if "repeats" in values:
            self._repeats = clamp(fx["fx.echo.feedback"], *FX_RANGES["fx.echo.feedback"])
        if values.get("echo", 0 if off else 1) <= ECHO_QUIET:           # it goes off, or stays off
            fx["fx.echo.feedback"] = 0
            if "echo" in values:
                fx["fx.echo.mix"] = ECHO_QUIET                          # why not a mix of 0: see mapping.ECHO_QUIET
        elif "echo" in values:
            fx["fx.echo.feedback"] = self._repeats
        changed = settings.set_fx(fx)
        settings.parked = self._repeats if self._echo_off() else None
        if changed:
            _engine.knobs.rearm(changed)      # a knob that is resting on one of these must not undo it
