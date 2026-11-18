# Pocket synth: the pads play a scale on the bass sound. Tilt bends the pitch, the TONE knob sets the brightness.
# The bottom two rows are the low octave and the top two rows sound one octave higher.
import box

SCALE = [0, 2, 3, 5, 7, 8, 10, 12]          # a minor scale, in semitones above the root


# Semitones above 55 Hz (an A) turned into a pitch in Hz
def note_hz(semitones):
    return 55 * 2 ** (semitones / 12)


@box.on_pad
def play_note(n):
    box.sounds["bass"].pitch = note_hz(SCALE[n % len(SCALE)] + 12 * (n // 8))
    box.sounds["bass"].play()
    box.screen.text("NOTE %d" % (n + 1))


@box.every(0.05)
def bend():
    box.sounds["bass"].tone = 800 + box.knobs.tone * 6000
