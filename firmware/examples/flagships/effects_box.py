# my_box.py: the finished effects box. Pads 1 to 8 play sounds. Pads 9 to 12 start a beat, and PLAY stops it.
# Pads 13 to 16 are effects. Hold one and everything changes. Let go and your own knob settings come back.
import box

DUB = 13                                    # pads count from 0 in code, so this is pad 14 on the box
EFFECTS = {                                 # pad: the name on the screen, and the settings it changes
    12: ("CRUNCH", {"drive": 0.4, "lofi": 0.55}),
    13: ("DUB", {"echo": 0.4, "repeats": 0.6, "time": 0.5}),
    14: ("SLAP", {"echo": 0.35, "repeats": 0, "time": 0.09}),
    15: ("LO-FI", {"lofi": 0.8}),
}

held = []                                   # the effect pads you are holding, oldest first
yours = {}                                  # your own settings, kept safe while an effect covers them


def dub():                                  # DUB's echo fits the beat, so its settings are worked out each time
    step = box.beat.step_ms() / 1000
    time = 3 * step if 3 * step < 0.501 else 2 * step       # the box's longest echo is half a second
    more = 0.1 * round(3 * abs(box.motion.tilt_x()))        # with a motion sensor, a tilt adds repeats
    return {"echo": 0.4, "repeats": 0.6 + more, "time": time}


def set_effects():
    wanted = dict(yours)
    for pad in held:                        # two at once? They add up, and the newest wins where they clash
        wanted.update(dub() if pad == DUB else EFFECTS[pad][1])
    for setting in wanted:
        setattr(box.effects, setting, wanted[setting])      # the same as box.effects.echo = 0.4


@box.on_pad
def effect_on(n):
    if n in EFFECTS:
        name, changes = EFFECTS[n]
        for setting in changes:
            if setting not in yours:
                yours[setting] = getattr(box.effects, setting)
        held.append(n)
        set_effects()
        box.screen.text(name, 60)


@box.on_release
def effect_off(n):
    if n not in held:
        return
    held.remove(n)
    set_effects()
    for setting in list(yours):             # forget the ones that are back under your knobs
        if not any(setting in EFFECTS[pad][1] for pad in held):
            del yours[setting]
    if held:
        box.screen.text(EFFECTS[held[-1]][0], 60)
    else:
        box.screen.clear()


@box.every(0.1)
def follow_the_beat():                      # DUB stays in time when the tempo changes
    if DUB in held:
        set_effects()


@box.on_pad
def start_beat(n):
    if 8 <= n <= 11:
        box.beat.queue(n - 8)               # waits for the bar to end if a beat is playing
        box.beat.play()
        if not held:
            box.screen.text("BEAT %d" % (n - 7), 1)
