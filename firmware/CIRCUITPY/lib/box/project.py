# project.json: load, fill defaults, validate. Pure Python: runs on CircuitPython and on CPython for tests.
# The app writes this file; simple mode only ever changes data here. Keep in sync with docs/project-format.md and app/src/project/types.ts.

FORMAT = 1
WAVES = ("sine", "triangle", "square", "saw", "noise", "clip")
PAD_COUNT = 16
STEPS = 16
MAX_PATTERNS = 16
TEMPO_MIN, TEMPO_MAX = 60, 180

SOUND_DEFAULTS = {
    "wave": "sine", "pitch": 220, "drop": None, "attack_ms": 1, "decay_ms": 200,
    "tone_hz": 0, "resonance": 0.7, "volume": 0.8, "fx": 0, "layer": None, "choke": None, "clip": None,
}
LAYER_DEFAULTS = {"wave": "sine", "pitch": 220, "decay_ms": 200, "volume": 0.5}


def clone(value):
    """Deep copy for JSON-like data (CircuitPython has no copy module)."""
    if isinstance(value, dict):
        return {k: clone(v) for k, v in value.items()}
    if isinstance(value, list):
        return [clone(v) for v in value]
    return value


def clamp(x, lo, hi):
    return lo if x < lo else hi if x > hi else x


def _num(d, key, lo, hi, errors, where):
    v = d.get(key)
    if not isinstance(v, (int, float)) or isinstance(v, bool):
        errors.append("%s.%s should be a number" % (where, key))
        return
    if v < lo or v > hi:
        errors.append("%s.%s is %s; allowed %s to %s" % (where, key, v, lo, hi))
        d[key] = clamp(v, lo, hi)


def normalize_sound(raw, name, errors):
    s = clone(SOUND_DEFAULTS)
    s.update(raw or {})
    where = "sounds." + name
    if s["wave"] not in WAVES:
        errors.append("%s.wave '%s' is not one of %s" % (where, s["wave"], ", ".join(WAVES)))
        s["wave"] = "sine"
    if s["wave"] == "clip" and not s.get("clip"):
        errors.append(where + " uses wave 'clip' but names no clip file")
    _num(s, "pitch", 20, 12000, errors, where)
    _num(s, "attack_ms", 0, 2000, errors, where)
    _num(s, "decay_ms", 5, 5000, errors, where)
    _num(s, "volume", 0, 1, errors, where)
    _num(s, "fx", 0, 1, errors, where)
    _num(s, "tone_hz", 0, 20000, errors, where)
    if s["drop"] is not None:
        d = s["drop"]
        if not isinstance(d, dict):
            errors.append(where + ".drop should be {\"octaves\": n, \"ms\": n}")
            s["drop"] = None
        else:
            d.setdefault("octaves", 1)
            d.setdefault("ms", 60)
            _num(d, "octaves", 0, 6, errors, where + ".drop")
            _num(d, "ms", 1, 2000, errors, where + ".drop")
    if s["layer"] is not None:
        layer = clone(LAYER_DEFAULTS)
        layer.update(s["layer"])
        if layer["wave"] not in WAVES or layer["wave"] == "clip":
            errors.append(where + ".layer.wave must be a synth wave")
            layer["wave"] = "sine"
        _num(layer, "pitch", 20, 12000, errors, where + ".layer")
        _num(layer, "decay_ms", 5, 5000, errors, where + ".layer")
        _num(layer, "volume", 0, 1, errors, where + ".layer")
        s["layer"] = layer
    return s


def normalize_pattern(raw, sound_names, errors, where):
    out = {}
    for name, steps in (raw or {}).items():
        if name not in sound_names:
            errors.append("%s uses unknown sound '%s'" % (where, name))
            continue
        if not isinstance(steps, str):
            errors.append("%s.%s should be a 16-character string like 'x...x...'" % (where, name))
            continue
        steps = (steps + "." * STEPS)[:STEPS]
        out[name] = "".join("x" if c in "xX1" else "." for c in steps)
    return out


def load(text):
    """Parse project.json text. Returns (project, errors). Never raises on bad content:
    the engine must boot with something playable even if a team's file is broken."""
    import json
    errors = []
    try:
        raw = json.loads(text)
    except ValueError as e:
        return default_project(), ["project.json is not valid JSON: %s" % e]
    if not isinstance(raw, dict):
        return default_project(), ["project.json should hold one object"]
    return normalize(raw, errors), errors


def normalize(raw, errors):
    p = clone(raw)
    if p.get("format", FORMAT) != FORMAT:
        errors.append("project format %s; this engine reads format %d" % (p.get("format"), FORMAT))
    p["format"] = FORMAT
    p.setdefault("name", "Untitled")
    p.setdefault("personality", "beat_machine")
    p.setdefault("volume", 0.6)
    _num(p, "volume", 0, 1, errors, "project")

    sounds = {}
    for name, s in (p.get("sounds") or {}).items():
        sounds[name] = normalize_sound(s, name, errors)
    if not sounds:
        errors.append("project has no sounds; using one sine beep")
        sounds["beep"] = normalize_sound({}, "beep", errors)
    p["sounds"] = sounds
    names = list(sounds.keys())

    pads = list(p.get("pads") or [])
    pads = (pads + [None] * PAD_COUNT)[:PAD_COUNT]
    for i, name in enumerate(pads):
        if name is not None and name not in sounds:
            errors.append("pad %d plays unknown sound '%s'" % (i + 1, name))
            pads[i] = None
    p["pads"] = pads

    beat = p.get("beat") or {}
    beat.setdefault("tempo", 120)
    beat.setdefault("swing", 0)
    beat.setdefault("current", 0)
    beat.setdefault("chain", [])
    _num(beat, "tempo", TEMPO_MIN, TEMPO_MAX, errors, "beat")
    _num(beat, "swing", 0, 0.6, errors, "beat")
    patterns = beat.get("patterns") or [{}]
    if len(patterns) > MAX_PATTERNS:
        errors.append("more than %d patterns; extra ones dropped" % MAX_PATTERNS)
        patterns = patterns[:MAX_PATTERNS]
    beat["patterns"] = [normalize_pattern(pt, names, errors, "beat.patterns[%d]" % i) for i, pt in enumerate(patterns)]
    beat["current"] = clamp(int(beat["current"]), 0, len(beat["patterns"]) - 1)
    beat["chain"] = [i for i in beat["chain"] if isinstance(i, int) and 0 <= i < len(beat["patterns"])]
    p["beat"] = beat

    for key in ("knobs", "moves", "hand", "fx", "screen", "midi"):
        merged = clone(DEFAULT_SECTIONS[key])
        merged.update(p.get(key) or {})
        p[key] = merged
    return p


DEFAULT_SECTIONS = {
    "knobs": {"tone": {"target": "selected.tone_hz", "min": 400, "max": 9000},
              "decay": {"target": "selected.decay_ms", "min": 20, "max": 1500},
              "fx": {"target": "fx.echo.mix", "min": 0, "max": 1}},
    "moves": {"when": "shift", "tilt_x": {"target": "none", "min": -12, "max": 12},
              "tilt_y": {"target": "none", "min": 0, "max": 1}, "shake": "none", "tap": "none"},
    "hand": {"swipe_up": "none", "swipe_down": "none", "swipe_left": "none", "swipe_right": "none",
             "distance": {"target": "none", "min": 0, "max": 1}, "colour": "none"},
    "fx": {"echo": {"mix": 0, "time_ms": 250, "feedback": 0.3}, "crush": 0, "drive": 0},
    "screen": {"boot_text": "313 READY", "logo": None, "play_view": "grid"},
    "midi": {"enabled": False, "channel": 1, "pad_notes": list(range(36, 52)), "knob_cc": [74, 71, 91]},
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
