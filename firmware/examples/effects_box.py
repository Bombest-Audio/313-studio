# my_box.py: placeholder for the effects processor starter.
import box


@box.on_pad
def pad_hit(n):                     # n is 0-15, from the bottom-left pad
    if n == 15:
        box.screen.text("DROP!")
        box.beat.next_pattern()


NAMES = {12: "DRY", 13: "CRUNCH", 14: "SPACE"}


@box.on_pad
def effect_pad(n):
    if n in NAMES:
        box.screen.text(NAMES[n])
