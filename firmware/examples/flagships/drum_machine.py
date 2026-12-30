# my_box.py: the finished drum machine. PLAY starts the beat. The top row is for performing.
#   FILL (pad 13): one bar of fill, starting on the next bar, then back to the beat
#   BREAK (pad 14): the break plays while you hold the pad
#   SUB DROP (pad 15): a falling boom        NEXT (pad 16): verse to hook, or hook to verse
import box

VERSE, HOOK, FILL, BREAK = 0, 1, 2, 3       # the four patterns. Pattern 1 on the Beat page is 0 here
NAMES = ["VERSE", "HOOK", "FILL", "BREAK"]

home = VERSE                                # the pattern the beat goes back to
fill_waiting = False                        # True from the FILL press until the fill starts
shown = None                                # the last name on the screen


def show(pattern):
    global shown
    if pattern != shown and pattern < len(NAMES):
        box.screen.text(NAMES[pattern], 1)
    shown = pattern


def line_up():                              # choose what plays when this bar ends
    box.beat.queue(FILL if fill_waiting else home)


@box.on_shake                               # with a motion sensor, a shake plays the fill too
def play_fill():
    global fill_waiting
    fill_waiting = True
    line_up()
    box.beat.play()                         # does nothing if the beat is already playing


@box.on_pad
def perform(n):
    global home
    if n == 12:
        play_fill()
    elif n == 13:
        box.beat.select(BREAK)              # select changes now. queue waits for the bar to end
        show(BREAK)
    elif n == 14:
        box.screen.text("DROP!", 1)
    elif n == 15:
        home = VERSE if home == HOOK else HOOK
        if box.beat.current != BREAK:       # still holding BREAK? It goes there when you let go
            line_up()


@box.on_release
def end_break(n):
    if n == 13 and box.beat.current == BREAK:
        box.beat.select(home)
        show(home)
        if fill_waiting:
            line_up()


@box.on_step
def follow(step):                           # runs on all 16 steps. The bar starts on step 0
    global home, fill_waiting
    if step != 0:
        return
    pattern = box.beat.current
    if pattern == FILL and fill_waiting:
        fill_waiting = False
        line_up()                           # the fill lasts one bar, so line up the way home
    elif pattern != FILL and pattern != BREAK:
        home = pattern                      # you can also pick a pattern with the PATTERN key
    show(pattern)
