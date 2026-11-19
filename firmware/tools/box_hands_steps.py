# The hands check: box_check.py --hands asks a person to press every pad and key and turn every knob, one at a time,
# and this file checks that the box saw the right one. It finds what no program can: a pad that is not soldered, two
# pads wired the wrong way round, a key with the wrong name, a switch that sticks or fires its neighbour too, a pad
# diode that lets three held pads make a fourth answer, a knob that does not reach its ends, turns backwards, skips
# part of its travel or moves another knob.
#
# Like box_check_steps.py it runs on the box itself (CircuitPython) and on a computer (the tests use a pretend
# person), so it uses nothing that only one of them has.
#
# run(engine, go, say) returns a list of (passed, what was checked, what it got, what it wanted).
#   go(ms, each=None)   runs the engine for ms
#   say(text)           tells the person what to do: "PAD 3", "PADS 1 4 13", "KEY SOUND", "KNOB TONE LEFT"
#                       (describe() makes it a sentence)
# While it runs, presses are only watched. They are not passed on to the engine, so PLAY does not start the beat
# and SHIFT + PLAY does not save.
PAD_COUNT = 16
KEYS = ("SOUND", "PATTERN", "TEMPO", "STEP", "MUTE", "PLAY", "SHIFT", "LIVE")
KNOBS = ("TONE", "DECAY", "FX")
LOW, HIGH = 0.05, 0.95          # a knob must read this low turned all the way left and this high all the way right
BANDS = (0.2, 0.4, 0.6, 0.8)    # turned slowly right, it must read something in each of these stretches
STEADY = 0.15                   # the other knobs may not move further than this while one is turned
QUIET_MS = 1000                 # first, this long with hands off: nothing may report a press by itself
SETTLE_MS = 300                 # after a press is let go, this long for anything else to answer
SHOW_MS = 200                   # OK or NO stays on the screen this long before the next ask
LOST = "the box lost some presses: run it again"
CHORDS = ((1, 4, 13), (16, 13, 4))  # three corners each (pads count from 1, bottom left): see ask_chord
ROWS = ("bottom", "second", "third", "top")
PLACES = ("first", "second", "third", "fourth")


def chord_name(numbers):
    return "pads %s together" % ", ".join([str(n) for n in numbers])


def expected():
    """The name of every result run() gives, in order. box_check.py checks a hands run against this list, so a
    box that skipped a control cannot pass."""
    return (["nothing is pressed by itself"] + ["pad %d" % (n + 1) for n in range(PAD_COUNT)]
            + [chord_name(numbers) for numbers in CHORDS] + ["key %s" % name for name in KEYS]
            + ["knob %s" % name for name in KNOBS] + ["nothing else answered"])


def where(number):
    """Where pad `number` (1 to 16) is: "bottom left" for a corner, "second row, third from the left" otherwise."""
    row, column = (number - 1) // 4, (number - 1) % 4
    if row in (0, 3) and column in (0, 3):
        return "%s %s" % (ROWS[row], "left" if column == 0 else "right")
    return "%s row, %s from the left" % (ROWS[row], PLACES[column])


def describe(text):
    """The sentence for the person, from what run() says. "PAD 7" -> where pad 7 is."""
    words = text.split()
    if words[0] == "PAD":
        n = int(words[1]) - 1
        return "Press pad %d: %s row, %s from the left" % (n + 1, ROWS[n // 4], PLACES[n % 4])
    if words[0] == "PADS":
        numbers = [int(w) for w in words[1:]]
        listed = ", ".join([str(n) for n in numbers[:-1]]) + " and %d" % numbers[-1]
        return "Hold pads %s down together, then let go: %s" % (listed, ", ".join([where(n) for n in numbers]))
    if words[0] == "KEY":
        return "Press the %s key" % words[1]
    if words[0] == "KNOB":
        return "Turn the %s knob slowly all the way %s" % (words[1], words[2].lower())
    return "Take your hands off the box for a moment"


def run(e, go, say, wait_ms=15000):
    results = []
    pressed = []                                # ("pad", n) or ("key", name), in the order the hardware reported them
    down = set()                                # the ones that have gone down and not come back up
    lost = []                                   # not empty: the box dropped some presses (its queue filled up)
    chord = []                                  # the pads of the chord being asked for
    together = []                               # not empty: all of them were down at the same moment
    real_poll = e.hw.poll
    brush_rule = e.hw.roll_off.on

    def poll(now):
        for event in real_poll(now):            # the real read also keeps the knob readings fresh
            if event[0] in ("pad", "key"):
                what = (event[0], event[1])
                if event[2]:
                    pressed.append(what)
                    down.add(what)
                else:
                    down.discard(what)
            elif event[0] == "lost_input":
                lost.append(True)
            if chord and not together and all(p in down for p in chord):
                together.append(True)           # checked after every event, so even a quick chord is seen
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

    def names_of(presses):
        return ", ".join([name_of(press) for press in presses])

    def ask_for(kind, which, label):
        """Ask for one pad or key. It passes only if that one went down, came back up, and nothing else answered."""
        say(label)
        e.screen_text(label, wait_ms / 1000)
        wait_until(lambda: bool(pressed))
        want = name_of((kind, which))
        let_go()
        if lost:
            got = LOST                          # what was seen is not the whole story, so it proves nothing
        elif not pressed:
            got = "nothing happened"
        else:
            if pressed[0] != (kind, which):
                got = name_of(pressed[0]) + " answered"
            elif down:
                got = names_of(sorted(down, key=name_of)) + " stayed down"
            elif len(pressed) > 1:
                got = names_of(pressed[1:]) + " answered too"
            else:
                got = want
        verdict(want, got)

    def ask_chord(numbers):
        """Ask for three pads held down together: all of them down at the same moment, then all up, and nothing
        else. Three corners of the grid: a pad diode that lets current back makes the fourth corner answer too,
        which one pad at a time never shows."""
        want = [("pad", n - 1) for n in numbers]
        what = chord_name(numbers)
        label = "PADS " + " ".join([str(n) for n in numbers])
        chord[:] = want
        say(label)
        e.screen_text(label, wait_ms / 1000)
        wait_until(lambda: bool(together) or bool(lost) or bool(extra(want)))
        let_go()
        if lost:
            got = LOST
        elif not pressed:
            got = "nothing happened"
        elif extra(want):
            got = names_of(extra(want)) + " answered too"
        elif not together:
            got = "never all down at once"
        elif down:
            got = names_of(sorted(down, key=name_of)) + " stayed down"
        else:
            got = what
        verdict(what, got)

    def extra(want):
        """The presses beyond one of each wanted pad: another pad, or a wanted one twice."""
        more = list(pressed)
        for press in want:
            if press in more:
                more.remove(press)
        return more

    def let_go():
        """After a press: wait for everything to come back up, then a moment more for anything else to answer."""
        if pressed and not lost:
            wait_until(lambda: not down or lost)    # a person lets go; a stuck switch does not
            go(SETTLE_MS)                       # a second switch that fires a moment later still counts

    def verdict(what, got):
        """Note the result, show it, and start the next ask clean. No press is thrown away unread: one that comes
        after this counts against the next ask."""
        results.append((got == what, what, got, what))
        clear()
        e.screen_text("OK" if results[-1][0] else "NO", 0.4)
        go(SHOW_MS)

    def clear():
        del pressed[:]
        del lost[:]
        del chord[:]
        del together[:]
        down.clear()                            # a stuck one is reported once, then left out of the next asks

    def nothing_answered(what):
        """The result for a stretch in which no press was wanted, and a clean start for what comes next."""
        got = LOST if lost else names_of(pressed) + " answered" if pressed else "quiet"
        clear()
        return (got == "quiet", what, got, "quiet")

    def turn(i, name, end, label, there):
        """Ask for one knob to be turned slowly to one end. Returns (where it settled, every reading on the way,
        the lowest and highest reading of each other knob). It waits until a reading is there(), then a moment
        more for the knob to come to rest, or until the wait runs out. Read on every pass, so nothing is missed."""
        readings = []
        others = {}

        def look():
            readings.append(e.hw.knob(i))
            for j in range(len(KNOBS)):
                if j != i:
                    value = e.hw.knob(j)
                    low, high = others.get(j, (value, value))
                    others[j] = (min(low, value), max(high, value))

        say("KNOB %s %s" % (name, end))
        e.screen_text(label, wait_ms / 1000)
        look()
        if wait_until(lambda: there(readings[-1]), look):
            go(SETTLE_MS, look)
        return readings[-1], readings, others

    def fall_back(readings):
        """The first drop of more than STEADY below the highest reading so far, as (high, low), or None. Turned
        right, a knob may wobble a little, but it must not go back down."""
        high = readings[0]
        for value in readings:
            if value < high - STEADY:
                return high, value
            high = max(high, value)
        return None

    def gap(readings):
        """The stretch between 0.2 and 0.8 with no reading in it, as (from, to), or None. A knob that skips part of
        its travel cannot be set there."""
        missing = [k for k in range(len(BANDS) - 1)
                   if not [v for v in readings if BANDS[k] <= v < BANDS[k + 1]]]
        if not missing:
            return None
        first = last = missing[0]
        while last + 1 in missing:
            last += 1
        return BANDS[first], BANDS[last + 1]

    e.hw.poll = poll
    e.hw.roll_off.on = False                    # in play a neighbour pad a moment later is ignored: here it is a fault
    try:
        say("WAIT")
        e.screen_text("HANDS OFF", QUIET_MS / 1000)
        go(QUIET_MS)
        results.append(nothing_answered("nothing is pressed by itself"))
        for n in range(PAD_COUNT):
            ask_for("pad", n, "PAD %d" % (n + 1))
        for numbers in CHORDS:
            ask_chord(numbers)
        for name in KEYS:
            ask_for("key", name, "KEY %s" % name)
        for i, name in enumerate(KNOBS):
            left, _, still_left = turn(i, name, "LEFT", "<< %s" % name, lambda value: value <= LOW)
            # A knob that would not read low on the left: wait for either end on the right, so a pot wired
            # backwards (it reads low on the right) is named for what it is.
            right, on_the_way, still_right = turn(i, name, "RIGHT", "%s >>" % name,
                                                  lambda value: value >= HIGH or (left > LOW and value <= LOW))
            got = "left %.2f, right %.2f" % (left, right)
            moved = [KNOBS[j] for j in sorted(still_left)
                     if max(still_left[j][1], still_right[j][1]) - min(still_left[j][0], still_right[j][0]) > STEADY]
            if left >= HIGH and right <= LOW:
                got = "backwards: " + got
            elif left <= LOW and right >= HIGH:
                hole = gap(on_the_way)
                back = fall_back(on_the_way)
                if hole:
                    got = "nothing read between %.2f and %.2f" % hole
                elif back:
                    got = "fell back from %.2f to %.2f on the way" % back
                elif moved:
                    got = "knob %s moved too" % moved[0]
                else:
                    got = "fine"
            results.append((got == "fine", "knob %s" % name, got, "left 0, right 1, every step between"))
            e.screen_text("OK" if got == "fine" else "NO", 0.4)
            go(SHOW_MS)
        results.append(nothing_answered("nothing else answered"))   # since the last key: no press was wanted
    finally:
        e.hw.poll = real_poll
        e.hw.roll_off.on = brush_rule
        e.screen_text("", 0)
    return results
