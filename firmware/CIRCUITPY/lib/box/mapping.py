# Turning knob and sensor readings into sound settings, and gestures into actions. Pure Python.
# A target is a dotted path into project.json, with "selected" standing for the selected pad's sound:
#   "selected.tone_hz", "sounds.bass.pitch", "all.tone_hz" (every sound the synth makes), "fx.echo.mix",
#   "beat.tempo", "beat.swing", "volume", or "none".

ACTIONS = ("none", "tempo_up", "tempo_down", "next_pattern", "prev_pattern",
           "randomize", "clear", "toggle_play")

# Settings a knob or sensor may drive. The app offers exactly these; anything else is refused.
SOUND_PARAMS = ("pitch", "decay_ms", "attack_ms", "tone_hz", "volume", "fx")
ALL_PARAMS = ("tone_hz", "decay_ms", "attack_ms")     # for "all.". No volume: a silent label sound must stay silent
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
    if target in GLOBAL_TARGETS or (parts[0] == "all" and len(parts) == 2 and parts[1] in ALL_PARAMS):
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


# Catch pickup: a knob that is not where the setting is does nothing until it reaches the setting.
PICKUP = 0.03               # within this of the setting's knob position counts as caught
TONE_OFF_AT = 0.99          # a TONE knob at its top end switches the filter off (tone_hz = 0 is "open")


def is_tone(path):
    return bool(path) and path.endswith(".tone_hz")


def inverse(value, spec, path=None):
    """Where the knob must sit (0..1) to match this setting's current value. The reverse of knob_value."""
    if is_tone(path) and value <= 0:
        return 1.0                                  # filter open = the top of the knob
    lo, hi = spec.get("min", 0), spec.get("max", 1)
    if hi == lo:
        return 0.0
    return max(0.0, min(1.0, (value - lo) / (hi - lo)))


def caught(raw, prev, want, window=PICKUP):
    """Has the knob reached `want`? Yes if it is within the window, or it moved across it since the last reading
    (a fast turn can jump over a small window between two readings)."""
    if abs(raw - want) <= window:
        return True
    return prev is not None and (prev - want) * (raw - want) < 0


def knob_setting(raw, spec, path=None):
    """The setting a knob position means. Like knob_value, but the top of a TONE knob means filter off."""
    if is_tone(path) and raw >= TONE_OFF_AT:
        return 0
    return knob_value(raw, spec)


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


# Drive and lo-fi (fx.drive, fx.crush, both 0..1) as settings for two audiofilters.Distortion stages.
# What the numbers mean comes from CircuitPython's shared-module/audiofilters/Distortion.c (10.0.x):
#   - WAVESHAPE turns drive d into k = 2d / (1.0001 - d) and plays (1 + k) x / (1 + k |x|). d = 1 makes k ~20000,
#     a square wave, so the drive stage stops at DRIVE_MAX (k ~38). Peaks stay at full scale; quiet parts get louder.
#   - LOFI zeroes the lowest round(drive * 14) bits of each 16-bit sample. CRUSH_MAX_BITS of them at fx.crush = 1.
#   - A stage with mix at or below 0.01 just copies its input, so a setting of 0 costs almost nothing.
DRIVE_MAX = 0.95
CRUSH_MAX_BITS = 12
FX_OFF = 0.01

# The echo mix that box.effects stores for "no echo". Echo.c (10.3.2) doubles the mix setting, and when the result is
# 0.01 or less (a setting of 0.005 or less) it copies its input and neither reads nor writes its delay buffer. The old
# echo then stays in the buffer and plays the next time the mix goes up, however much later. 0.006 keeps the buffer
# filling (with no repeats, so the old echo is gone after one echo time) and plays it at 0.012, about -38 dB.
ECHO_QUIET = 0.006


def dirt_settings(drive, crush):
    """fx.drive and fx.crush in, ((drive, mix), (drive, mix)) out: one pair for each Distortion stage."""
    drive = min(max(drive, 0.0), 1.0)
    crush = min(max(crush, 0.0), 1.0)
    shape = (drive * DRIVE_MAX, 1.0 if drive > FX_OFF else 0.0)
    lofi = (crush * CRUSH_MAX_BITS / 14.0, 1.0 if crush > FX_OFF else 0.0)
    return shape, lofi


_PARTS = {"tone_hz": "TONE", "decay_ms": "DECAY", "attack_ms": "ATTACK", "pitch": "PITCH", "volume": "LEVEL",
          "fx": "SEND", "fx.echo.mix": "ECHO", "fx.echo.feedback": "REPEAT", "fx.crush": "LOFI", "fx.drive": "DRIVE",
          "beat.swing": "SWING", "beat.tempo": "BPM"}


_PARTS_MEMO = {}          # (path, value, semitones) -> (label, value). The screen asks again every draw, ~0.5 ms each on the box
PARTS_MEMO_MAX = 48       # when it fills it is emptied, so it can't grow without limit


def knob_parts(path, value, semitones=None):
    """A knob line's (label, value) for the screen: label up to 5 characters, value up to 8. See view.kline().
    Examples: ("TONE", "2400HZ"), ("TONE", "OFF"), ("DECAY", "350MS"), ("ECHO", "40%"), ("PITCH", "+3")."""
    key = (path, value, semitones)
    parts = _PARTS_MEMO.get(key)
    if parts is None:
        if len(_PARTS_MEMO) >= PARTS_MEMO_MAX:
            _PARTS_MEMO.clear()
        parts = _PARTS_MEMO[key] = _knob_parts(path, value, semitones)
    return parts


def _knob_parts(path, value, semitones):
    if path == "beat.tempo":
        return "BPM", "%d" % round(value)
    if path == "volume":
        return "VOL", "%d%%" % round(value * 100)
    if semitones is not None:
        return "PITCH", "%+d" % round(semitones)
    if path == "beat.swing":
        return "SWING", "%d%%" % round(value * 100)
    if path == "fx.echo.mix" and value <= ECHO_QUIET:
        value = 0
    param = path.split(".")[-1]
    if path in _PARTS:
        label = _PARTS[path]
    else:
        label = _PARTS.get(param, param.upper())[:5]
    if param == "tone_hz":
        return label, "OFF" if value <= 0 else "%dHZ" % round(value)
    if param in ("decay_ms", "attack_ms"):
        return label, "%dMS" % round(value)
    if param == "pitch":
        return label, "%dHZ" % round(value)
    return label, "%d%%" % round(value * 100)
