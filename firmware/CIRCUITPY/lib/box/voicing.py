# How one hit of a sound spreads into notes, and the music key. Pure Python: runs on CircuitPython and on CPython for
# tests. sound.py builds the synthio notes; the app mirrors this in app/src/audio/synthParts.ts.
# - chord: one hit plays the chord's notes (CHORDS, semitones from the note)
# - voices: unison copies of the note, detune_cents apart
# - wobble: a filter that moves with the beat ("1/8") or at a rate in Hz
# - the music key: a tonic and a scale, so code can ask for the notes that fit
from .notes import midi, name as note_name

CHORDS = {
    "5": (0, 7), "maj": (0, 4, 7), "min": (0, 3, 7), "sus4": (0, 5, 7),
    "maj7": (0, 4, 7, 11), "min7": (0, 3, 7, 10), "min9": (0, 3, 10, 14),
}
MAX_VOICES = 3
# a wobble rate as part of a bar: how many beat steps (16ths) one wobble lasts
RATE_STEPS = {"1/1": 16.0, "1/2": 8.0, "1/4": 4.0, "1/8": 2.0, "1/8t": 4.0 / 3.0, "1/16": 1.0}

SCALES = {
    "major": (0, 2, 4, 5, 7, 9, 11), "minor": (0, 2, 3, 5, 7, 8, 10), "dorian": (0, 2, 3, 5, 7, 9, 10),
    "phrygian": (0, 1, 3, 5, 7, 8, 10), "harmonic_minor": (0, 2, 3, 5, 7, 8, 11), "major_pent": (0, 2, 4, 7, 9),
    "minor_pent": (0, 3, 5, 7, 10), "blues": (0, 3, 5, 6, 7, 10), "chromatic": tuple(range(12)),
}
SCALE_WORDS = {"major": "major", "minor": "minor", "dorian": "dorian", "phrygian": "phrygian",
               "harmonic minor": "harmonic_minor", "major pentatonic": "major_pent",
               "minor pentatonic": "minor_pent", "blues": "blues", "chromatic": "chromatic"}
TONICS = ("C", "C#", "D", "Eb", "E", "F", "F#", "G", "Ab", "A", "Bb", "B")
MUSIC_DEFAULT = {"key": "A", "scale": "minor_pent"}


def chord_semis(chord):
    """The semitones above the note each chord note plays: (0,) for no chord."""
    return CHORDS.get(chord, (0,)) if chord else (0,)


def detunes(voices, cents):
    """The cents each unison copy is tuned by: 1 voice (0,), 2 (-c, c), 3 (-c, 0, c)."""
    n = max(1, min(MAX_VOICES, int(voices or 1)))
    if n == 1 or not cents:
        return (0.0,) * n
    if n == 2:
        return (-float(cents), float(cents))
    return (-float(cents), 0.0, float(cents))


def spread(recipe):
    """[(semitones, cents)] of every note one hit plays: chord notes (a chord plays 1 voice each) or unison copies."""
    semis = chord_semis(recipe.get("chord"))
    if len(semis) > 1:
        return [(s, 0.0) for s in semis]
    return [(0, c) for c in detunes(recipe.get("voices", 1), recipe.get("detune_cents", 0))]


def wobble_hz(rate, step_ms):
    """A wobble's rate in Hz: a number is Hz; "1/8" is one wobble every eighth note at the beat's speed."""
    if isinstance(rate, str):
        steps = RATE_STEPS.get(rate, 2.0)
        return 1000.0 / (max(step_ms, 1) * steps)
    return float(rate)


# ---------- the music key ----------
def tonic_name(text):
    """"a", "A", "F#", "Bb" -> the tonic as the box writes it, or None."""
    if not isinstance(text, str) or not text.strip():
        return None
    t = text.strip()
    t = t[0].upper() + t[1:]
    m = midi(t + "4")
    return None if m is None else TONICS[m % 12]


def parse_key(text):
    """"A minor", "C major", "F# minor pentatonic", "D blues" -> {"key": tonic, "scale": scale}, or None."""
    if not isinstance(text, str):
        return None
    words = text.strip().split(None, 1)
    if not words:
        return None
    tonic = tonic_name(words[0])
    if tonic is None:
        return None
    rest = words[1].strip().lower().replace("_", " ") if len(words) > 1 else "major"
    scale = SCALE_WORDS.get(rest) or (rest.replace(" ", "_") if rest.replace(" ", "_") in SCALES else None)
    if scale is None:
        return None
    return {"key": tonic, "scale": scale}


def key_text(music):
    words = {v: k for k, v in SCALE_WORDS.items()}
    return "%s %s" % (music["key"], words.get(music["scale"], music["scale"]))


def scale_notes(music, octave=3, count=None):
    """The scale's notes from the tonic at `octave`, one octave and the top tonic: A minor -> A3 B3 C4 ... A4."""
    steps = SCALES.get(music.get("scale"), SCALES["minor_pent"])
    root = midi((music.get("key") or "A") + str(octave))
    if root is None:
        root = 57
    n = (len(steps) + 1) if count is None else count
    out = []
    for i in range(n):
        m = root + 12 * (i // len(steps)) + steps[i % len(steps)]
        out.append(note_name(TONICS[m % 12] + str(m // 12 - 1)))
    return out
