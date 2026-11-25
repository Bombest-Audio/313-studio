# my_box.py: your team's code. The 16 pads are 16 notes, low to high from the bottom left.
# Change WAVE, ROOT or SCALE below and press Run. Every pad plays your new notes.
import box


@box.on_pad
def pad_hit(n):                     # n is 0-15, from the bottom-left pad
    if n == 15:
        box.screen.text("DROP!")
        box.beat.next_pattern()


WAVE = "triangle"                   # try "sine", "square" or "saw"
ROOT = 110                          # the note on pad 1, in Hz. 110 is a low A
SCALE = [0, 3, 5, 7, 10]            # steps up from ROOT. 12 steps up is the same note, higher


@box.on_start
def tune_pads():                    # runs once, when the box starts. Your own sounds stay as they are
    for pad in range(16):
        name = "n%d" % (pad + 1)
        if name in box.sounds:
            octave, place = divmod(pad, len(SCALE))
            steps = SCALE[place] + 12 * octave
            box.sounds[name].pitch = round(ROOT * 2 ** (steps / 12), 2)
            box.sounds[name].wave = WAVE
