# Note names, wave bands and the sound moves (word knobs). Pure Python: runs on CircuitPython and on CPython for tests.
# The app does the same math in TypeScript. firmware/tests/fixtures/sound_moves.json holds cases both test suites run.
# Every result is rounded the same way on both sides: Hz to 2 places (to whole Hz for tone_hz), ms to 1 place, and
# levels and octaves to 3 places.
import math

from .kit import closest      # the nearest name to a typo (kit drums use it too)

# ---------- note names ----------
_STEPS = {"C": 0, "D": 2, "E": 4, "F": 5, "G": 7, "A": 9, "B": 11}
PITCH_LO, PITCH_HI = 20, 12000      # project.SOUND_RANGES "pitch" (not imported, so this module stays light)


def _rd(x, places):
    """Round half up to `places` decimals, the way the app does (Math.floor(x * 10^p + 0.5) / 10^p)."""
    f = 10 ** places
    return math.floor(x * f + 0.5) / f


def _clean(name):
    """Spaces off the ends, and the music signs for sharp and flat as # and b (an AI chat may answer with them)."""
    return name.strip().replace("\u266f", "#").replace("\u266d", "b")


def _whole(text):
    """True for an octave like "3" or "-1": plain digits only (CPython's isdigit takes other scripts' digits too)."""
    digits = text[1:] if text[:1] == "-" else text
    return bool(digits) and all("0" <= c <= "9" for c in digits)


def midi(name):
    """A note name -> its MIDI number (C4 = 60, A4 = 69), or None. "C3", "F#2", "Bb4", "c3", "B\u266d2" are all
    fine."""
    if not isinstance(name, str):
        return None
    s = _clean(name)
    if len(s) < 2 or s[0].upper() not in _STEPS:
        return None
    n = _STEPS[s[0].upper()]
    rest = s[1:]
    if rest[:1] == "#":
        n, rest = n + 1, rest[1:]
    elif rest[:1] == "b":
        n, rest = n - 1, rest[1:]
    if not _whole(rest):
        return None
    octave = int(rest)
    if not -1 <= octave <= 9:
        return None
    return 12 * (octave + 1) + n


def note_error(value):
    return 'a note is a name like "C3", "F#2" or "Bb4". It got %r.' % (value,)


def hz(value):
    """A pitch: a number of Hz, or a note name ("C3"; A4 = 440). Returns Hz, or raises ValueError a student can act
    on. Never a MIDI number: 60 is 60 Hz."""
    if isinstance(value, (int, float)) and not isinstance(value, bool):
        if value != value or value in (float("inf"), float("-inf")):
            raise ValueError("a pitch needs a real number of Hz, like 220")
        return value
    m = midi(value)
    if m is None:
        raise ValueError(note_error(value))
    f = _rd(440.0 * 2 ** ((m - 69) / 12.0), 2)
    if not PITCH_LO <= f <= PITCH_HI:
        raise ValueError("%s is %s Hz; the box plays notes from %d to %d Hz" % (value, f, PITCH_LO, PITCH_HI))
    return f


def name(value):
    """The note name as it is kept: letter in capitals, the rest as written ("bb4" -> "Bb4", "C\u266f3" -> "C#3")."""
    s = _clean(value)
    return s[0].upper() + s[1:]


# ---------- wave bands (sound.py builds the tables) ----------
# Band-limited saw, square and pulse: one 512-sample table per octave band. A note uses the band whose top is at or
# above its pitch (the pitch it lands on, after any drop or rise), so its highest harmonic stays under HARM_TOP.
BAND_TOPS = (110, 220, 440, 880, 1760, 3520)
HARM_TOP = 9000
SINE_ABOVE = 4400     # above this even the second harmonic would pass 9 kHz: the note plays a sine
PULSE_DUTY = 0.25


def band(pitch):
    """The band a note at `pitch` Hz plays from: 0 to 5, or len(BAND_TOPS) for "play a sine"."""
    if pitch > SINE_ABOVE:
        return len(BAND_TOPS)
    for i, top in enumerate(BAND_TOPS):
        if pitch <= top:
            return i
    return len(BAND_TOPS) - 1


def harmonics(wave, b):
    """[(k, amplitude)] for band b: harmonics up to HARM_TOP / the band's top, Lanczos-smoothed so the edges don't
    ring. A square keeps the odd ones. A pulse (25%) is sin(pi k d) / k; sound.py plays it as cosines."""
    top = int(HARM_TOP // BAND_TOPS[b])
    out = []
    for k in range(1, top + 1):
        if wave == "square" and k % 2 == 0:
            continue
        x = math.pi * k / (top + 1)
        sigma = math.sin(x) / x
        if wave == "pulse":
            a = math.sin(math.pi * k * PULSE_DUTY) / k
        else:
            a = 1.0 / k
        if abs(a) > 1e-6:                   # sin(pi k / 4) is 0 for every fourth harmonic of the pulse
            out.append((k, a * sigma))
    return out


# ---------- moves ----------
MOVES = ("bright", "punch", "length", "space", "fat")   # applied in this order
MOVE_MAX = 3
SYNTH = ("sine", "triangle", "square", "saw", "pulse")
TONE_LO, TONE_HI = 40, 9700
NOT_MOVES = ("lower", "higher", "octave", "pitch")


def _clamp(x, lo, hi):
    return lo if x < lo else hi if x > hi else x


def check_moves(moves, errors, where="moves"):
    """{move: step} -> {move: whole step -3..3}, the ones that can be used. What was wrong goes into errors."""
    out = {}
    if not isinstance(moves, dict):
        errors.append('%s should be a group like {"bright": 1}' % where)
        return out
    for key, m in moves.items():
        if key not in MOVES:
            if key in NOT_MOVES:
                errors.append('%s: %s is not a move. Set "note" instead, like "C3"' % (where, key))
            else:
                errors.append('%s: there is no move called %s. Did you mean %s? Moves: %s'
                              % (where, key, closest(key, MOVES), ", ".join(MOVES)))
            continue
        if not isinstance(m, (int, float)) or isinstance(m, bool) or m != m or m in (float("inf"), float("-inf")):
            errors.append("%s.%s should be a whole number from -3 to 3" % (where, key))
            continue
        step = int(math.floor(abs(m) + 0.5)) * (1 if m >= 0 else -1)
        if abs(step) > MOVE_MAX:
            errors.append("%s.%s is %s; moves go from -3 to 3, so it used %d" % (where, key, m, _clamp(step, -3, 3)))
            step = _clamp(step, -MOVE_MAX, MOVE_MAX)
        if step:
            out[key] = step
    return out


def layer_hz(pitch, semis):
    return _rd(pitch * 2 ** (semis / 12.0), 2)


def apply_moves(s, moves):
    """Change sound s (a full recipe, project.normalize_sound's fields) in place by moves, from check_moves().
    Moves work on the sound as it is now, not on a preset. 0 changes nothing."""
    wave = s.get("wave")
    for key in MOVES:
        m = moves.get(key, 0)
        if not m:
            continue
        if key == "bright":
            t = s.get("tone_hz") or 0
            if t or m < 0:                       # tone off is fully open: brighter leaves it off, darker starts at the top
                t = t or TONE_HI
                s["tone_hz"] = int(_clamp(math.floor(t * 2 ** (0.5 * m) + 0.5), TONE_LO, TONE_HI))
        elif key == "punch":
            a = s.get("attack_ms", 1)
            a = a * 0.5 ** m if m > 0 else max(a, 1) * 3 ** (-m)
            s["attack_ms"] = _clamp(_rd(a, 1), 0, 2000)
            s["decay_ms"] = _clamp(_rd(s["decay_ms"] * 0.9 ** m, 1), 5, 5000)
            d = s.get("drop")
            if m > 0 and isinstance(d, dict) and d.get("octaves", 0) > 0:
                d["octaves"] = _clamp(_rd(d["octaves"] + 0.25 * m, 3), -4, 6)
        elif key == "length":
            s["decay_ms"] = _clamp(_rd(s["decay_ms"] * 1.6 ** m, 1), 5, 5000)
            s["release_ms"] = _clamp(_rd(s.get("release_ms", 150) * 1.6 ** m, 1), 5, 3000)
        elif key == "space":
            s["fx"] = _clamp(_rd(s.get("fx", 0) + 0.15 * m, 3), 0, 1)
        elif key == "fat":
            if wave in ("kit", "clip"):
                continue
            if m <= -1:
                s["layer"] = None
            elif s.get("layer"):
                s["layer"]["volume"] = _clamp(_rd(s["layer"]["volume"] + 0.35 * m, 3), 0, 1)
            else:
                s["layer"] = {"wave": wave if wave in SYNTH else "sine", "pitch": layer_hz(s["pitch"], -12),
                              "semis": -12, "decay_ms": s["decay_ms"], "volume": _clamp(_rd(0.35 * m, 3), 0, 1)}
    return s
