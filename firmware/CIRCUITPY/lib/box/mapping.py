# Turning knob and sensor readings into sound settings, and gestures into actions. Pure Python.
# A target is a dotted path into project.json, with "selected" standing for the selected pad's sound:
#   "selected.tone_hz", "sounds.bass.pitch", "fx.echo.mix", "beat.tempo", "beat.swing", "volume", or "none".

ACTIONS = ("none", "tempo_up", "tempo_down", "next_pattern", "prev_pattern",
           "randomize", "clear", "toggle_play")

# Settings a knob or sensor may drive. The app offers exactly these; anything else is refused.
SOUND_PARAMS = ("pitch", "decay_ms", "attack_ms", "tone_hz", "volume", "fx")
GLOBAL_TARGETS = ("fx.echo.mix", "fx.echo.feedback", "fx.crush", "fx.drive", "beat.tempo", "beat.swing", "volume")


def resolve(target, selected_sound):
    """Return the concrete project path for a target, or None for 'none'/invalid."""
    if not target or target == "none":
        return None
    parts = target.split(".")
    if parts[0] == "selected" and len(parts) == 2 and parts[1] in SOUND_PARAMS:
        return None if selected_sound is None else "sounds.%s.%s" % (selected_sound, parts[1])
    if parts[0] == "sounds" and len(parts) == 3 and parts[2] in SOUND_PARAMS:
        return target
    if target in GLOBAL_TARGETS:
        return target
    return None


def scale(x, lo, hi):
    """x in 0..1 (knobs, distance, light) or -1..1 (tilt) mapped onto lo..hi.
    Tilt uses the full -1..1 range: -1 -> lo, 0 -> middle, 1 -> hi."""
    return lo + (hi - lo) * x


def knob_value(raw01, spec):
    return scale(raw01, spec.get("min", 0), spec.get("max", 1))


def tilt_value(tilt, spec, base=None):
    """Tilt -1..1. For a pitch target with base set, the min/max are an offset in semitones around the base."""
    lo, hi = spec.get("min", -1), spec.get("max", 1)
    offset = scale((tilt + 1) / 2, lo, hi)
    if base is None:
        return offset
    return base * (2 ** (offset / 12.0))


def smooth(prev, new, amount=0.25):
    """One-pole low-pass for noisy sensors: amount 0..1 of the way to the new value per call."""
    return new if prev is None else prev + (new - prev) * amount


def changed_enough(prev, new, lo, hi, fraction=0.005):
    """Skip tiny changes so a resting knob doesn't flood the synth or the live link."""
    return prev is None or abs(new - prev) > abs(hi - lo) * fraction


# Knob readings jitter by a fraction of a percent. steady() smooths them so a resting knob stays still,
# while the ends still reach exactly 0 and 1.
KNOB_SMOOTH = 0.3           # one-pole low-pass amount per reading (readings come 50 times a second)
KNOB_DEADBAND = 0.008       # the shown value moves only when the smoothed one has moved further than this
KNOB_EDGE = 0.01            # within this of an end counts as the end


def steady(ema, shown, raw):
    """One knob reading in, (ema, shown) out. Keep both between calls; start with (None, None)."""
    ema = raw if ema is None else ema + (raw - ema) * KNOB_SMOOTH
    if ema <= KNOB_EDGE:
        target = 0.0
    elif ema >= 1.0 - KNOB_EDGE:
        target = 1.0
    else:
        target = ema
    if shown is None or abs(target - shown) > KNOB_DEADBAND or target in (0.0, 1.0):
        shown = target
    return ema, shown


_LABELS = {"tone_hz": "TONE", "decay_ms": "DECAY", "attack_ms": "ATTACK", "pitch": "PITCH",
           "volume": "LEVEL", "fx": "SEND", "fx.echo.mix": "ECHO", "fx.echo.feedback": "REPEAT",
           "fx.crush": "LOFI", "fx.drive": "DRIVE", "beat.swing": "SWING"}


def knob_label(path, value, semitones=None):
    """What the screen shows (up to 10 characters) while a knob changes the setting at `path`."""
    if path == "beat.tempo":
        return "%d BPM" % round(value)
    if semitones is not None:
        return "PITCH %+d" % round(semitones)
    if path == "volume":
        return "VOL %d%%" % round(value * 100)
    if path in _LABELS:
        return "%s %d%%" % (_LABELS[path], round(value * 100))
    param = path.split(".")[-1]
    name = _LABELS.get(param, param.upper()[:6])
    if param == "tone_hz" and value <= 0:
        return "TONE OFF"
    if param in ("volume", "fx"):
        return "%s %d%%" % (name, round(value * 100))
    return "%s %d" % (name, round(value))
