# The hands check: box_check.py --hands asks a person to press every pad and key and turn every knob, one at a time,
# and this file checks that the box saw the right one. It finds what no program can: a pad that is not soldered, two
# pads wired the wrong way round, a key with the wrong name, a knob that does not reach its ends.
#
# Like box_check_steps.py it runs on the box itself (CircuitPython) and on a computer (the tests use a pretend
# person), so it uses nothing that only one of them has.
#
# run(engine, go, say) returns a list of (passed, what was checked, what it got, what it wanted).
#   go(ms, each=None)   runs the engine for ms
#   say(text)           tells the person what to do: "PAD 3", "KEY SOUND", "KNOB TONE" (describe() makes it a sentence)
# While it runs, presses are only watched. They are not passed on to the engine, so PLAY does not start the beat
# and SHIFT + PLAY does not save.
PAD_COUNT = 16
KEYS = ("SOUND", "PATTERN", "TEMPO", "STEP", "MUTE", "PLAY", "SHIFT", "LIVE")
KNOBS = ("TONE", "DECAY", "FX")
LOW, HIGH = 0.05, 0.95          # a knob must get this close to each end
QUIET_MS = 1000                 # first, this long with hands off: nothing may report a press by itself
ROWS = ("bottom", "second", "third", "top")
PLACES = ("first", "second", "third", "fourth")


def describe(text):
    """The sentence for the person, from what run() says. "PAD 7" -> where pad 7 is."""
    words = text.split()
    if words[0] == "PAD":
        n = int(words[1]) - 1
        return "Press pad %d: %s row, %s from the left" % (n + 1, ROWS[n // 4], PLACES[n % 4])
    if words[0] == "KEY":
        return "Press the %s key" % words[1]
    if words[0] == "KNOB":
        return "Turn the %s knob all the way left, then all the way right" % words[1]
    return "Take your hands off the box for a moment"


def run(e, go, say, wait_ms=15000):
    results = []
    pressed = []                                # ("pad", n) or ("key", name), in the order the hardware reported them
    real_poll = e.hw.poll

    def poll(now):
        for event in real_poll(now):            # the real read also keeps the knob readings fresh
            if event[0] in ("pad", "key") and event[2]:
                pressed.append((event[0], event[1]))
        return []                               # watched, not passed on

    def wait_until(done, each=None):
        """Run until done() is true or the wait runs out. each() is called on every pass of the loop."""
        start = e.clock()
        while e.clock() - start < wait_ms:
            go(50, each)
            if done():
                return True
        return False

    def name_of(press):
        kind, which = press
        return "pad %d" % (which + 1) if kind == "pad" else "key %s" % which

    def ask_for(kind, which, label):
        """Ask for one pad or key and note whether that one, another one, or nothing answered."""
        del pressed[:]
        say(label)
        e.screen_text(label, wait_ms / 1000)
        wait_until(lambda: bool(pressed))
        want = name_of((kind, which))
        if not pressed:
            results.append((False, want, "nothing happened", want))
        elif pressed[0] == (kind, which):
            results.append((True, want, want, want))
        else:
            results.append((False, want, name_of(pressed[0]) + " answered", want))
        e.screen_text("OK" if results[-1][0] else "NO", 0.4)
        go(300)                                 # time to let go before the next one is asked for

    e.hw.poll = poll
    try:
        say("WAIT")
        e.screen_text("HANDS OFF", QUIET_MS / 1000)
        go(QUIET_MS)
        results.append((not pressed, "nothing is pressed by itself",
                        "quiet" if not pressed else name_of(pressed[0]) + " answered", "quiet"))
        for n in range(PAD_COUNT):
            ask_for("pad", n, "PAD %d" % (n + 1))
        for name in KEYS:
            ask_for("key", name, "KEY %s" % name)
        for i, name in enumerate(KNOBS):
            reach = [e.hw.knob(i), e.hw.knob(i)]            # the lowest and highest reading seen

            def look():                                     # every pass, so a quick turn is not missed
                value = e.hw.knob(i)
                reach[0], reach[1] = min(reach[0], value), max(reach[1], value)

            say("KNOB %s" % name)
            e.screen_text("%s L+R" % name, wait_ms / 1000)
            ok = wait_until(lambda: reach[0] <= LOW and reach[1] >= HIGH, look)
            results.append((ok, "knob %s" % name, "%.2f to %.2f" % (reach[0], reach[1]), "0 to 1"))
            e.screen_text("OK" if ok else "NO", 0.4)
            go(300)
    finally:
        e.hw.poll = real_poll
        e.screen_text("", 0)
    return results
