# my_box.py: placeholder for the melodic synth starter.
import box


@box.on_pad
def pad_hit(n):                     # n is 0-15, from the bottom-left pad
    if n == 15:
        box.screen.text("DROP!")
        box.beat.next_pattern()


ROOT = 110
SCALE = [0, 3, 5, 7, 10]


@box.on_start
def tune():
    for i in range(16):
        step = SCALE[i % len(SCALE)] + 12 * (i // len(SCALE))
        box.sounds["n%d" % (i + 1)].pitch = ROOT * 2 ** (step / 12)
