# Start from nothing: this code only shows what you touch. Press a pad, a key, turn a knob, tilt or wave.
# The screen says what it was and its value. Now make it yours: change what each one does.
import box

# Last values we showed, so the screen only changes when something really moved.
last = {"tone": -1, "decay": -1, "fx": -1, "tilt": 0.0, "hand": 0.0}


@box.on_start
def start():
    # remember where the knobs are now, so nothing shows until one really moves
    for name in ("tone", "decay", "fx"):
        last[name] = round(getattr(box.knobs, name) * 100)


@box.on_pad
def pad(n):
    box.screen.text("PAD %d" % (n + 1))      # pads count 1 to 16 from the bottom left


@box.on_key
def key(name):
    box.screen.text(name)


@box.on_shake
def shake():
    box.screen.text("SHAKE")


@box.on_tap
def tap():
    box.screen.text("TAP")


def moved(name, value, step):
    """True when value is at least `step` away from what we last showed for name."""
    if abs(value - last[name]) < step:
        return False
    last[name] = value
    return True


@box.every(0.1)
def watch():
    for name in ("tone", "decay", "fx"):
        value = round(getattr(box.knobs, name) * 100)         # knob 0 to 100
        if moved(name, value, 3):
            box.screen.text("%s %d" % (name.upper(), value))
    tilt = round(box.motion.tilt_x(), 1) + 0.0         # + 0.0 turns -0.0 into 0.0
    if moved("tilt", tilt, 0.2):
        box.screen.text("TILT %.1f" % tilt)
    hand = round(box.hand.distance(), 1) + 0.0
    if moved("hand", hand, 0.2):
        box.screen.text("HAND %.1f" % hand)
