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


# When the box starts, this sets n1 to n16 from the lines you changed above.
# Nothing changed above? It leaves every sound as the Sounds page made it.
# Once you change a line, use New sound from this one to make a note your own.
# SHIFT + SOUND gives the saved note, and Run tunes it again.
# To get the first notes back, put the lines back and press Save to box.
@box.on_start
def tune_pads():
    new_wave = WAVE != 'triangle'                                 # leave this line as it is
    new_notes = ROOT != 110 or tuple(SCALE) != (0, 3, 5, 7, 10)   # leave this line as it is
    for pad in range(16):
        name = "n%d" % (pad + 1)
        if name in box.sounds and new_wave:
            box.sounds[name].wave = WAVE
        if name in box.sounds and new_notes:
            octave, place = divmod(pad, len(SCALE))
            steps = SCALE[place] + 12 * octave
            box.sounds[name].pitch = round(ROOT * 2 ** (steps / 12), 2)
