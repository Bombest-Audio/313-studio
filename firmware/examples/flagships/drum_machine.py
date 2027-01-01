# my_box.py: the finished drum machine. PLAY starts the beat. The top row is for performing.
#   FILL (pad 13): one bar of fill, starting on the next bar, then back to the beat
#   BREAK (pad 14): the break plays while you hold the pad
#   SUB DROP (pad 15): a falling boom        NEXT (pad 16): verse to hook, or hook to verse
#   FILL, BREAK and NEXT end a song chain.
import box

VERSE, HOOK, FILL, BREAK = 0, 1, 2, 3       # the four patterns. Pattern 1 on the Beat page is 0 here
NAMES = ["VERSE", "HOOK", "FILL", "BREAK"]

home = VERSE                                # the pattern the beat goes back to
fill_waiting = False                        # True until the fill ends or PLAY stops
shown = None                                # the last name on the screen


def show(pattern):
    global shown
    if pattern != shown and pattern < len(NAMES):
        box.screen.text(NAMES[pattern], 1)
    shown = pattern


def line_up():                              # choose what plays when this bar ends
    box.beat.queue(FILL if fill_waiting else home)


def find_home():
    global home, fill_waiting
    picked = box.beat.queued
    if fill_waiting and box.beat.current != FILL and picked != FILL:
        fill_waiting = False
    if picked is not None and picked != FILL and picked != home:
        home = picked
        fill_waiting = False
    elif box.beat.current not in (FILL, BREAK) and picked is None:
        home = box.beat.current
    elif box.beat.current == BREAK and not box.pads.pressed(13):
        home = BREAK


@box.on_key
def transport(name):
    global fill_waiting
    if name == "PATTERN" and fill_waiting and box.beat.current != FILL and not box.pads.pressed(13):
        fill_waiting = False
        box.beat.queue(home)
    elif name == "PLAY" and not box.beat.playing:
        if fill_waiting and box.beat.current == FILL:
            box.beat.select(home)
        fill_waiting = False


@box.on_shake                               # with a motion sensor, a shake plays the fill too
def play_fill():
    global fill_waiting
    find_home()
    fill_waiting = True
    if not box.pads.pressed(13):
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
        find_home()
        home = VERSE if home == HOOK else HOOK
        if not box.pads.pressed(13):        # a held break goes there when you let go
            if box.beat.current == FILL and fill_waiting:
                box.beat.queue(home)
            else:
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
    global fill_waiting
    if step != 0:
        return
    pattern = box.beat.current
    if pattern == FILL and fill_waiting:
        box.beat.queue(home)                # the fill lasts one bar, so line up the way home
    elif pattern != FILL and pattern != BREAK:
        if fill_waiting and pattern == home:
            fill_waiting = False
        else:
            find_home()                     # you can also pick a pattern with the PATTERN key
    show(pattern)
