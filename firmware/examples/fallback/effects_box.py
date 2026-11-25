# my_box.py: your team's code. Pads 1 to 12 are dry sounds, and the beat plays them too.
# Pads 13, 14 and 15 change them all, then play your last sound again so you hear the change.
import box


@box.on_pad
def pad_hit(n):                     # n is 0-15, from the bottom-left pad
    if n == 15:
        box.screen.text("DROP!")
        box.beat.next_pattern()


last = None                         # the last dry sound you played
lengths = {}                        # how long each dry sound is when nothing changes it


@box.on_start
def measure():
    for n in range(12):
        name = box.pads.sound(n)
        if name:
            lengths[name] = box.sounds[name].decay
            if round(lengths[name], 3) == 0.06:         # saved while CHOP was on
                lengths[name] = 0.3


@box.on_pad
def remember(n):
    global last
    if n < 12 and box.pads.sound(n):
        last = box.pads.sound(n)


# LIVE records sounds, not effects. A recording always plays dry and whole.
def change(word, send, longest):    # send is how much echo, 0 to 1. longest is in seconds
    for name in lengths:
        box.sounds[name].fx = send
        box.sounds[name].decay = min(lengths[name], longest)
    box.screen.text(word)
    name = last or box.pads.sound(0)
    if name:
        box.sounds[name].play()


@box.on_pad
def dry(n):
    if n == 12:
        change("DRY", 0, 5)


@box.on_pad
def chop(n):                        # cut every sound short
    if n == 13:
        change("CHOP", 0, 0.06)


@box.on_pad
def space(n):                       # send every sound to the echo
    if n == 14:
        change("SPACE", 0.6, 5)
