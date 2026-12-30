# my_box.py: the finished synth. Pads 1 to 12 are notes, pads 13 to 16 are chords you hold. PLAY starts a slow beat.
# Change KEY and press Run. All 16 pads move to the new key, and every one of them still fits.
import box

KEY = "A minor pentatonic"                  # try "C major pentatonic", "E blues" or "D minor"

ALL_NOTES = ["C", "C#", "D", "Eb", "E", "F", "F#", "G", "Ab", "A", "Bb", "B"]
VOICES = ["n%d" % (i + 1) for i in range(12)] + ["chord1", "chord2", "chord3", "chord4"]
DRUMS = ["kick", "hat", "rim"]
labels = [""] * 16                          # what the screen says for each pad


def tune(pad, note, label):
    labels[pad] = label
    if VOICES[pad] in box.sounds:
        box.sounds[VOICES[pad]].note = note


@box.on_start
def tune_pads():
    box.music.key = KEY
    notes = box.music.scale(2)[:-1] + box.music.scale(3)[:-1] + box.music.scale(4)[:-1]
    for pad in range(12):
        tune(pad, notes[pad], notes[pad])
    # A chord starts on one note of the key. These numbers count up from the key note, 12 to an octave.
    steps = [9, 5, 0, 7] if "major" in box.music.key else [0, 8, 3, 10]
    root = ALL_NOTES.index(box.music.key.split()[0])
    for i in range(4):
        name = ALL_NOTES[(root + steps[i]) % 12]
        tune(12 + i, name + "3", name + ("m" if i == 0 else ""))     # the first chord is minor


@box.on_pad
def show_note(n):
    box.screen.text(labels[n], 0.7)


@box.every(0.1)
def keep_drums():                           # knobs 1 and 2 shape every sound. This keeps the drums as they were
    for name in DRUMS:
        if name in box.sounds and (box.sounds[name].tone or box.sounds[name].decay < 5):
            box.sounds[name].tone = 0
            box.sounds[name].decay = 5


@box.every(0.05)
def theremin():                             # with a hand sensor: a closer hand makes the next note brighter
    hand = box.hand.distance()              # 0 when nothing is there, or there is no sensor
    if hand > 0.05:
        for name in VOICES:
            if name in box.sounds:
                box.sounds[name].tone = 500 + 6000 * hand
