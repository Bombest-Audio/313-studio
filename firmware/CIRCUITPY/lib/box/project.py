# project.json: load, fill defaults, validate. Pure Python: runs on CircuitPython and on CPython for tests.
# The app writes this file; simple mode only ever changes data here. Keep in sync with docs/project-format.md and app/src/project/types.ts.

from . import kit as kitmod
from . import notes as notesmod
from . import voicing

FORMAT = 1
WAVES = ("sine", "triangle", "square", "saw", "noise", "clip", "kit", "pulse", "warm", "dirty", "organ", "chip_tri",
         "pulse12")
SYNTH_RES_MAX = 2.0         # a synth wave's resonance: more clips inside the filter, whatever the volume
FILTERS = ("low", "high", "band")
PAD_COUNT = 16
STEPS = 16
MAX_PATTERNS = 16
TEMPO_MIN, TEMPO_MAX = 60, 180

SOUND_DEFAULTS = {
    "wave": "sine", "pitch": 220, "drop": None, "attack_ms": 1, "decay_ms": 200,
    "tone_hz": 0, "resonance": 0.7, "volume": 0.8, "fx": 0, "layer": None, "choke": None, "clip": None,
    "kit": None, "note": None, "hold": False, "release_ms": 150, "filter": "low", "like": None,
    "sweep": None, "wobble": None, "vibrato": None, "chord": None, "voices": 1, "detune_cents": 0, "glide_ms": 0,
    "ring_ratio": 0,
}
LAYER_DEFAULTS = {"wave": "sine", "pitch": 220, "decay_ms": 200, "volume": 0.5, "semis": None}
EDIT_KEYS = ("moves",)      # read once when a sound is made or changed, then dropped (never stored)
# The number settings of a sound and the range each one allows, in the order they are checked.
SOUND_RANGES = (
    ("pitch", 20, 12000), ("attack_ms", 0, 2000), ("decay_ms", 5, 5000), ("volume", 0, 1), ("fx", 0, 1),
    ("tone_hz", 0, 20000),
    ("resonance", 0.1, 10),      # the filter's Q; synthio needs a number above 0
    ("release_ms", 5, 3000),     # a held sound's fade after the pad comes up
    ("voices", 1, 3), ("detune_cents", 0, 40), ("glide_ms", 0, 1000), ("ring_ratio", 0, 16),
)

SWING_MAX = 0.6             # most swing the beat allows
KNOB_CC_MAX = 119           # the highest MIDI controller number a knob may send (see check_midi)
KNOB_CC_DEFAULT = (74, 71, 91)   # what TONE, DECAY and FX send when a project does not say
KNOB_LABELS = ("TONE", "DECAY", "FX")


def clone(value):
    """Deep copy for JSON-like data (CircuitPython has no copy module)."""
    if isinstance(value, dict):
        return {k: clone(v) for k, v in value.items()}
    if isinstance(value, list):
        return [clone(v) for v in value]
    return value


def clamp(x, lo, hi):
    return lo if x < lo else hi if x > hi else x


def is_number(v):
    """A real number: an int or a float, but not True/False, NaN or infinity."""
    return isinstance(v, (int, float)) and not isinstance(v, bool) and v == v and v not in (float("inf"), float("-inf"))


def need_number(what, value, example):
    """For values that come from team code. Returns value, or raises a TypeError a student can act on."""
    if not is_number(value):
        raise TypeError("%s needs a number, like %s. It got %r." % (what, example, value))
    return value


def sound_range(key):
    """(lowest, highest) allowed for a number setting of a sound, such as "pitch"."""
    for name, lo, hi in SOUND_RANGES:
        if name == key:
            return lo, hi
    raise KeyError(key)


def _num(d, key, lo, hi, errors, where, default=None):
    """Check a number setting. A value that is not a number is replaced by default (lo when none is given),
    so a hand-edited or imported file can never leave text where the engine does arithmetic."""
    v = d.get(key)
    if not is_number(v):
        errors.append("%s.%s should be a number" % (where, key))
        d[key] = clamp(lo if default is None else default, lo, hi)
        return
    if v < lo or v > hi:
        errors.append("%s.%s is %s; allowed %s to %s" % (where, key, v, lo, hi))
        d[key] = clamp(v, lo, hi)


def _dict(value, errors, where):
    """value if it is a group of settings, else an empty one (with a message)."""
    if value is None:
        return {}
    if not isinstance(value, dict):
        errors.append("%s should be a group of settings; using the defaults" % where)
        return {}
    return value


def _kit_sound(s, given, where, errors, kit):
    """A drum from the kit (sounds/kit/kit.json). kit is its voices ({name: voice}), or None when the box has no kit
    loaded: then the name is kept as it is and the box plays a blip for it. With a kit, a name that is not one of its
    drums becomes the closest one. Pitch and decay default to the drum as baked."""
    err = kitmod.name_error(s["kit"], kit, where + ".kit")
    if err:
        errors.append(err)
        s["kit"] = kitmod.closest(s["kit"] if isinstance(s["kit"], str) else "kick", kit)
    elif not isinstance(s["kit"], str) or not s["kit"]:
        errors.append(where + " uses wave 'kit' but names no drum")
        s["kit"] = None
    voice = kit.get(s["kit"]) if kit else None
    if voice:
        if "pitch" not in given:
            s["pitch"] = voice["root_hz"]
        if "decay_ms" not in given:
            s["decay_ms"] = voice["length_ms"]
    if s["layer"] is not None:
        errors.append(where + ".layer: a kit drum has no layer; layer ignored")
        s["layer"] = None


def _presets():
    """lib/box/presets.py (made by tools/make_presets.py from docs/presets.json), or None if this box has none."""
    try:
        from . import presets
        return presets
    except ImportError:
        return None


def preset_names():
    mod = _presets()
    return mod.names() if mod else ()


def preset(name):
    """A preset's recipe fields as a new dict, or None if there is no preset called name."""
    mod = _presets()
    return mod.fields(name) if mod and isinstance(name, str) else None


def preset_error(like, where):
    """None if like names a preset, else a message with the closest name."""
    names = preset_names()
    if isinstance(like, str) and like in names:
        return None
    if not names:
        return '%s: this box has no presets, so like "%s" is ignored' % (where, like)
    return '%s "%s" is not a preset. Did you mean "%s"?' % (where, like, notesmod.closest(like, names))


def _from_preset(given, where, errors):
    """The fields a sound starts from: the preset named by like (if any) under the fields given."""
    like = given.get("like")
    if like is None:
        return given
    err = preset_error(like, where + ".like")
    if err:
        errors.append(err)
        out = dict(given)
        out["like"] = None
        return out
    base = preset(like)
    for key in ("family", "tags", "description", "name"):
        base.pop(key, None)                  # what a preset says about itself: not part of a sound
    if "pitch" in given and "note" not in given:
        base.pop("note", None)               # a pitch given here wins over the preset's note
    base.update(given)
    return base


def _note(s, where, errors):
    """note ("C3") wins over pitch: pitch becomes the note's Hz. A name the box can't read is dropped."""
    if s["note"] is None:
        return
    try:
        if not isinstance(s["note"], str):
            raise ValueError(notesmod.note_error(s["note"]))
        s["pitch"] = notesmod.hz(s["note"])
        s["note"] = notesmod.name(s["note"])
    except ValueError as e:
        errors.append("%s.note: %s" % (where, e))
        s["note"] = None


def _drop(s, where, errors):
    d = s["drop"]
    if not isinstance(d, dict):
        errors.append(where + ".drop should be {\"octaves\": n, \"ms\": n}")
        s["drop"] = None
        return
    d.setdefault("octaves", 1)
    d.setdefault("ms", 60)
    _num(d, "octaves", -4, 6, errors, where + ".drop", 1)      # below 0 the pitch starts low and rises to the note
    _num(d, "ms", 1, 2000, errors, where + ".drop", 60)


def _layer(s, where, errors):
    layer = clone(LAYER_DEFAULTS)
    layer.update(_dict(s["layer"], errors, where + ".layer"))
    if layer["wave"] not in WAVES or layer["wave"] in ("clip", "kit"):
        errors.append(where + ".layer.wave must be a synth wave")
        layer["wave"] = "sine"
    _num(layer, "pitch", 20, 12000, errors, where + ".layer", LAYER_DEFAULTS["pitch"])
    _num(layer, "decay_ms", 5, 5000, errors, where + ".layer", LAYER_DEFAULTS["decay_ms"])
    _num(layer, "volume", 0, 1, errors, where + ".layer", LAYER_DEFAULTS["volume"])
    if layer["semis"] is not None:           # the layer follows the note at this interval, so a new note stays in tune
        _num(layer, "semis", -24, 24, errors, where + ".layer", 0)
    s["layer"] = layer


def _group(s, key, where, errors, example):
    """A group setting (sweep, wobble, vibrato): a dict, or None. Anything else is dropped with a message."""
    g = s[key]
    if g is None:
        return None
    if not isinstance(g, dict):
        errors.append("%s.%s should be a group like %s" % (where, key, example))
        s[key] = None
        return None
    return g


def _motion_parts(s, where, errors):
    """sweep, wobble, vibrato, chord, voices and ring: what makes a sound move, thicken or ring."""
    g = _group(s, "sweep", where, errors, '{"octaves": 2, "ms": 200}')
    if g is not None:
        g.setdefault("octaves", 2)
        g.setdefault("ms", 200)
        _num(g, "octaves", -4, 4, errors, where + ".sweep", 2)
        _num(g, "ms", 20, 4000, errors, where + ".sweep", 200)
    g = _group(s, "wobble", where, errors, '{"rate": "1/8", "octaves": 1}')
    if g is not None:
        g.setdefault("rate", "1/8")
        g.setdefault("octaves", 1)
        if isinstance(g["rate"], str):
            if g["rate"] not in voicing.RATE_STEPS:
                errors.append("%s.wobble.rate '%s' is not one of %s, or a number of Hz"
                              % (where, g["rate"], ", ".join(voicing.RATE_STEPS)))
                g["rate"] = "1/8"
        else:
            _num(g, "rate", 0.05, 12, errors, where + ".wobble", 2)
        _num(g, "octaves", 0, 4, errors, where + ".wobble", 1)
        if s["sweep"] is not None:
            errors.append(where + " has a sweep and a wobble; the wobble moves the filter, the sweep is ignored")
            s["sweep"] = None
    g = _group(s, "vibrato", where, errors, '{"rate_hz": 5.5, "cents": 15}')
    if g is not None:
        g.setdefault("rate_hz", 5.5)
        g.setdefault("cents", 15)
        g.setdefault("delay_ms", 0)
        _num(g, "rate_hz", 0.5, 10, errors, where + ".vibrato", 5.5)
        _num(g, "cents", 0, 1200, errors, where + ".vibrato", 15)
        _num(g, "delay_ms", 0, 2000, errors, where + ".vibrato", 0)
    chord = s["chord"]
    if chord is not None and (not isinstance(chord, str) or chord not in voicing.CHORDS):
        errors.append("%s.chord '%s' is not one of %s" % (where, chord, ", ".join(voicing.CHORDS)))
        s["chord"] = None
    s["voices"] = int(s["voices"] + 0.5)
    if s["chord"] and s["voices"] > 1:
        errors.append(where + " plays a chord, so it plays 1 voice per note")
        s["voices"] = 1
    if 0 < s["ring_ratio"] < 0.25:
        s["ring_ratio"] = 0.25


def _synth_parts(s, where, errors):
    """hold, filter and the resonance cap of a synth wave."""
    if not isinstance(s["hold"], bool):
        errors.append(where + ".hold should be true or false")
        s["hold"] = s["hold"] is True
    if s["filter"] not in FILTERS:
        errors.append("%s.filter '%s' is not one of %s" % (where, s["filter"], ", ".join(FILTERS)))
        s["filter"] = "low"
    if s["wave"] in notesmod.SYNTH and s["resonance"] > SYNTH_RES_MAX:
        errors.append("%s.resonance is %s; a %s wave allows up to %s" % (where, s["resonance"], s["wave"],
                                                                      SYNTH_RES_MAX))
        s["resonance"] = SYNTH_RES_MAX


def normalize_sound(raw, name, errors, kit=None):
    """kit: the voices of the loaded drum kit, {name: voice} (kit.parse()["voices"]), or None.
    A sound may say like (a preset to start from) and moves (word knobs, applied last and never stored)."""
    s = clone(SOUND_DEFAULTS)
    where = "sounds." + name
    given = _from_preset(_dict(raw, errors, where), where, errors)
    moves = given.get("moves")
    s.update(given)
    s.pop("moves", None)
    if s["wave"] not in WAVES:
        errors.append("%s.wave '%s' is not one of %s" % (where, s["wave"], ", ".join(WAVES)))
        s["wave"] = "sine"
    if s["wave"] == "clip" and not s.get("clip"):
        errors.append(where + " uses wave 'clip' but names no clip file")
    _note(s, where, errors)
    for key, lo, hi in SOUND_RANGES:
        _num(s, key, lo, hi, errors, where, SOUND_DEFAULTS[key])
    _synth_parts(s, where, errors)
    _motion_parts(s, where, errors)
    if s["drop"] is not None:
        _drop(s, where, errors)
    if s["layer"] is not None:
        _layer(s, where, errors)
    if s["wave"] == "kit":
        _kit_sound(s, given, where, errors, kit)
    if moves is not None:
        notesmod.apply_moves(s, notesmod.check_moves(moves, errors, where + ".moves"))
    return s


def normalize_pattern(raw, sound_names, errors, where):
    out = {}
    for name, steps in _dict(raw, errors, where).items():
        if name not in sound_names:
            errors.append("%s uses unknown sound '%s'" % (where, name))
            continue
        if not isinstance(steps, str):
            errors.append("%s.%s should be a 16-character string like 'x...x...'" % (where, name))
            continue
        steps = (steps + "." * STEPS)[:STEPS]
        out[name] = "".join("x" if c in "xX1" else "." for c in steps)
    return out


def load(text, kit=None):
    """Parse project.json text. Returns (project, errors). Never raises on bad content:
    the engine must boot with something playable even if a team's file is broken.
    kit: the loaded drum kit's voices (see normalize_sound), or None."""
    import json
    errors = []
    try:
        raw = json.loads(text)
    except ValueError as e:
        return default_project(), ["project.json is not valid JSON: %s" % e]
    if not isinstance(raw, dict):
        return default_project(), ["project.json should hold one object"]
    try:
        return normalize(raw, errors, kit), errors
    except Exception as e:          # a shape normalize() did not expect: boot on the fallback rather than not at all
        return default_project(), errors + ["project.json has a value the engine cannot read (%s); using a fallback" % e]


def _normalize_sounds(p, errors, kit=None):
    sounds = {}
    for name, sound in _dict(p.get("sounds"), errors, "sounds").items():
        sounds[name] = normalize_sound(sound, name, errors, kit)
    if not sounds:
        errors.append("project has no sounds; using one sine beep")
        sounds["beep"] = normalize_sound({}, "beep", errors)
    return sounds


def _normalize_pads(p, sounds, errors):
    raw = p.get("pads")
    if raw is not None and not isinstance(raw, list):
        errors.append("pads should be a list of 16 sound names; using none")
        raw = []
    pads = (list(raw or []) + [None] * PAD_COUNT)[:PAD_COUNT]
    for i, name in enumerate(pads):
        if name is not None and not (isinstance(name, str) and name in sounds):
            errors.append("pad %d plays unknown sound '%s'" % (i + 1, name))
            pads[i] = None
    return pads


def _normalize_beat(p, sound_names, errors):
    beat = _dict(p.get("beat"), errors, "beat")
    beat.setdefault("tempo", 120)
    beat.setdefault("swing", 0)
    beat.setdefault("current", 0)
    beat.setdefault("chain", [])
    _num(beat, "tempo", TEMPO_MIN, TEMPO_MAX, errors, "beat", 120)
    _num(beat, "swing", 0, SWING_MAX, errors, "beat", 0)
    patterns = beat.get("patterns")
    if not isinstance(patterns, list) or not patterns:
        if patterns is not None:
            errors.append("beat.patterns should be a list of patterns; using one empty pattern")
        patterns = [{}]
    if len(patterns) > MAX_PATTERNS:
        errors.append("more than %d patterns; extra ones dropped" % MAX_PATTERNS)
        patterns = patterns[:MAX_PATTERNS]
    beat["patterns"] = [
        normalize_pattern(pt, sound_names, errors, "beat.patterns[%d]" % i) for i, pt in enumerate(patterns)
    ]
    count = len(beat["patterns"])
    current = beat["current"]
    if not isinstance(current, (int, float)) or isinstance(current, bool) or current != current \
            or current in (float("inf"), float("-inf")):
        errors.append("beat.current should be a whole number; using 0")
        current = 0
    beat["current"] = clamp(int(current), 0, count - 1)
    chain = beat["chain"] if isinstance(beat["chain"], list) else []
    if chain is not beat["chain"]:
        errors.append("beat.chain should be a list of pattern numbers; using none")
    beat["chain"] = [i for i in chain if isinstance(i, int) and not isinstance(i, bool) and 0 <= i < count]
    return beat


def normalize(raw, errors, kit=None):
    p = clone(raw)
    if p.get("format", FORMAT) != FORMAT:
        errors.append("project format %s; this engine reads format %d" % (p.get("format"), FORMAT))
    p["format"] = FORMAT
    p.setdefault("name", "Untitled")
    p.setdefault("personality", "beat_machine")
    p.setdefault("volume", 0.6)
    p["demo_lock"] = p.get("demo_lock") is True
    _num(p, "volume", 0, 1, errors, "project", 0.6)

    p["sounds"] = _normalize_sounds(p, errors, kit)
    p["pads"] = _normalize_pads(p, p["sounds"], errors)
    p["beat"] = _normalize_beat(p, list(p["sounds"].keys()), errors)
    p["music"] = check_music(p.get("music"), errors)

    for key in ("knobs", "moves", "hand", "fx", "screen", "midi"):
        merged = clone(DEFAULT_SECTIONS[key])
        merged.update(_dict(p.get(key), errors, key))
        p[key] = merged
    check_mappings(p, errors)
    check_moves(p["moves"], errors)
    check_fx(p["fx"], errors)
    check_screen(p["screen"], errors)
    check_midi(p["midi"], errors)
    return p


def check_music(raw, errors):
    """The music key: {"key": "A", "scale": "minor_pent"}. Code asks it for notes that fit (box.music)."""
    m = clone(voicing.MUSIC_DEFAULT)
    m.update(_dict(raw, errors, "music"))
    tonic = voicing.tonic_name(m["key"])
    if tonic is None:
        errors.append("music.key '%s' is not a note name like A or F#; using A" % (m["key"],))
        tonic = "A"
    m["key"] = tonic
    scale = m["scale"]
    if not isinstance(scale, str) or scale not in voicing.SCALES:
        errors.append("music.scale '%s' is not one of %s" % (scale, ", ".join(voicing.SCALES)))
        m["scale"] = "minor_pent"
    return {"key": m["key"], "scale": m["scale"]}


MOVES_WHEN = ("live", "always")


def check_mappings(p, errors):
    for name in list(p["knobs"].keys()):
        if name in DEFAULT_SECTIONS["knobs"]:
            check_mapping_default(p["knobs"], name, DEFAULT_SECTIONS["knobs"][name], errors)
        else:
            check_mapping_default(p["knobs"], name, None, errors)
    for name in ("tilt_x", "tilt_y"):
        check_mapping_default(p["moves"], name, DEFAULT_SECTIONS["moves"][name], errors)
    check_mapping_default(p["hand"], "distance", DEFAULT_SECTIONS["hand"]["distance"], errors)


def check_mapping_default(section, name, default, errors):
    m = section.get(name)
    if isinstance(m, dict) and isinstance(m.get("target"), str) and is_number(m.get("min")) and is_number(m.get("max")):
        return
    errors.append("%s should be a group with target, min and max; using the default" % name)
    section[name] = clone(default) if default else {"target": "none", "min": 0, "max": 1}


def check_moves(moves, errors):
    """moves.when is "live" (tilt works only while LIVE is held) or "always". Older projects say "shift", which
    meant the same thing for the box's one held key, so it loads as "live"."""
    if moves["when"] == "shift":
        moves["when"] = "live"
    if moves["when"] not in MOVES_WHEN:
        errors.append("moves.when '%s' is not one of %s; using live" % (moves["when"], ", ".join(MOVES_WHEN)))
        moves["when"] = "live"


PLAY_VIEWS = ("grid", "sound", "bpm", "message")
LOGO_SIZE = 32


def check_fx(fx, errors):
    echo = clone(DEFAULT_SECTIONS["fx"]["echo"])
    echo.update(_dict(fx["echo"], errors, "fx.echo"))
    fx["echo"] = echo
    _num(echo, "mix", 0, 1, errors, "fx.echo", 0)
    _num(echo, "time_ms", 20, 500, errors, "fx.echo", 250)
    _num(echo, "feedback", 0, 0.95, errors, "fx.echo", 0.3)
    _num(fx, "crush", 0, 1, errors, "fx")
    _num(fx, "drive", 0, 1, errors, "fx")


def check_screen(screen, errors):
    if screen["play_view"] not in PLAY_VIEWS:
        errors.append("screen.play_view '%s' is not one of %s" % (screen["play_view"], ", ".join(PLAY_VIEWS)))
        screen["play_view"] = "grid"
    screen["boot_text"] = str(screen["boot_text"])[:10]
    logo = screen["logo"]
    if logo is None:
        return
    ok = isinstance(logo, list) and len(logo) == LOGO_SIZE and all(
        isinstance(row, int) and not isinstance(row, bool) and 0 <= row < 2 ** LOGO_SIZE for row in logo)
    if not ok:
        errors.append("screen.logo should be 32 whole numbers, one per row of 32 pixels; logo ignored")
        screen["logo"] = None


def check_midi(midi, errors):
    _num(midi, "channel", 1, 16, errors, "midi", 1)
    midi["channel"] = int(midi["channel"])
    notes = midi["pad_notes"]
    if not isinstance(notes, list) or len(notes) != PAD_COUNT or not all(isinstance(n, int) and 0 <= n <= 127 for n in notes):
        errors.append("midi.pad_notes should be 16 note numbers from 0 to 127; using the default")
        midi["pad_notes"] = list(range(36, 52))
    ccs = midi["knob_cc"]
    if not isinstance(ccs, list) or len(ccs) != len(KNOB_CC_DEFAULT):
        errors.append("midi.knob_cc should be 3 controller numbers from 0 to %d; using the default" % KNOB_CC_MAX)
        midi["knob_cc"] = list(KNOB_CC_DEFAULT)
        return
    # Each knob is checked on its own, so one bad number does not throw away a team's other two choices.
    # 120 to 127 are MIDI's channel mode messages (123 is "all notes off"): a knob there would cut held notes.
    for i, n in enumerate(ccs):
        if not (isinstance(n, int) and not isinstance(n, bool) and 0 <= n <= KNOB_CC_MAX):
            errors.append("midi.knob_cc for the %s knob should be a controller number from 0 to %d; using %d"
                          % (KNOB_LABELS[i], KNOB_CC_MAX, KNOB_CC_DEFAULT[i]))
            ccs[i] = KNOB_CC_DEFAULT[i]


DEFAULT_SECTIONS = {
    "knobs": {"tone": {"target": "selected.tone_hz", "min": 400, "max": 9000},
              "decay": {"target": "selected.decay_ms", "min": 20, "max": 1500},
              "fx": {"target": "fx.echo.mix", "min": 0, "max": 1}},
    "moves": {"when": "live", "tilt_x": {"target": "none", "min": -12, "max": 12},
              "tilt_y": {"target": "none", "min": 0, "max": 1}, "shake": "none", "tap": "none"},
    "hand": {"swipe_up": "none", "swipe_down": "none", "swipe_left": "none", "swipe_right": "none",
             "distance": {"target": "none", "min": 0, "max": 1}, "colour": "none"},
    "fx": {"echo": {"mix": 0, "time_ms": 250, "feedback": 0.3}, "crush": 0, "drive": 0},
    "screen": {"boot_text": "313 READY", "logo": None, "play_view": "grid"},
    "midi": {"enabled": False, "channel": 1, "pad_notes": list(range(36, 52)), "knob_cc": list(KNOB_CC_DEFAULT)},
}


def default_project():
    p = normalize({"sounds": {"beep": {"wave": "sine", "pitch": 440, "decay_ms": 150}},
                   "pads": ["beep"] * PAD_COUNT}, [])
    p["name"] = "Fallback"
    return p


def set_path(project, path, value):
    """Apply a live-link 'set' like 'sounds.kick.decay_ms' or 'beat.tempo'. Returns an error string or None.
    Only existing keys can be changed, so a typo can't grow the file."""
    parts = path.split(".")
    node = project
    for key in parts[:-1]:
        if isinstance(node, list):
            try:
                node = node[int(key)]
            except (ValueError, IndexError):
                return "no such item: " + path
        elif isinstance(node, dict) and key in node and isinstance(node[key], (dict, list)):
            node = node[key]
        else:
            return "no such setting: " + path
    last = parts[-1]
    if isinstance(node, list):
        try:
            node[int(last)] = value
        except (ValueError, IndexError):
            return "no such item: " + path
        return None
    if last not in node:
        return "no such setting: " + path
    node[last] = value
    return None


def write_file(path, project):
    """Write a project to a file on the box. Raises OSError if the disk can't be written (boot.py decides that).
    Written to a .tmp file first, so a save that is cut short leaves the old file alone."""
    import json
    import os
    with open(path + ".tmp", "w") as f:
        f.write(json.dumps(project))
    try:
        os.remove(path)                 # FAT can't rename over an existing file
    except OSError:
        pass
    os.rename(path + ".tmp", path)
