# my_box.py: your team's code. The engine already plays the pads, the beat and the knobs;
# add your own behaviour here with hooks. Reference: the "box API" panel in 313 Studio.
import box


@box.on_pad
def pad_hit(n):                     # n is 0-15, from the bottom-left pad
    if n == 15:
        box.screen.text("DROP!")
        box.beat.next_pattern()
