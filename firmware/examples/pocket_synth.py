# Pocket synth: the pads play a scale on one synth sound. There is no beat, just your notes.
# Pads count from the bottom left. Each pad is one step up the scale, so the top pads are two octaves higher.
# On a box with a tilt sensor, tilt it left or right while you play to bend each new note down or up.
# The knobs are set on the Knobs page: TONE is brightness, DECAY is note length, FX is echo.
import box

SCALE = [0, 2, 3, 5, 7, 8, 10]         # a minor scale: steps above the first note, in semitones
ROOT_HZ = 110                           # the bottom-left pad plays this pitch (an A)
BEND = 2                                # a full tilt bends a note this many semitones


def note_hz(semitones):
    """Turn semitones above the root into a pitch in Hz. 12 semitones up doubles the pitch."""
    return ROOT_HZ * 2 ** (semitones / 12)


@box.on_pad
def play_note(n):
    octave = n // len(SCALE)                            # 0 for the first 7 pads, then 1, then 2
    step = SCALE[n % len(SCALE)]                        # where this pad sits in the scale
    bend = box.motion.tilt_x() * BEND                   # 0 when the box is flat or has no tilt sensor
    box.sounds["synth"].pitch = note_hz(step + 12 * octave + bend)
    box.sounds["synth"].play()
    box.screen.text("NOTE %d" % (n + 1))
