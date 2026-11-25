# Melody game: the box plays a melody, then you play it back in time.
# LISTEN: the pads on the screen light up as the melody plays.
# YOUR TURN: play the same pads, in the same rhythm. Then the screen shows how many you got.
# The melody is pattern 1 on the Beat page. Stop the beat to change it. Start it on step 5 or later:
# steps 1 to 4 are the count-in. Pattern 2 plays while it is your turn.
import box

MELODY_PATTERN = 0
PLAYER_PATTERN = 1
COUNT_IN_STEPS = 4
game = {"step": -1, "my_turn": False, "notes": set(), "total": None}


@box.on_start
def start():
    # Team code can be reloaded while the beat is running.
    box.beat.stop()
    box.beat.select(MELODY_PATTERN)
    box.beat.play()


@box.every(0.02)
def follow_the_beat():
    if not box.beat.playing:
        game["step"] = -1
        game["my_turn"] = False
        game["notes"].clear()
        game["total"] = None
        return

    step = box.beat.step
    if step < 0:
        # PLAY has been pressed and the first step has yet to sound.
        if box.beat.current != MELODY_PATTERN:
            box.beat.select(MELODY_PATTERN)
        return

    if game["step"] < 0 or step < game["step"]:
        new_bar()
    game["step"] = step


@box.on_key
def transport(name):
    if name == "PLAY":
        follow_the_beat()


def new_bar():
    # Leave time for the grid to return before the first melody note, even at a faster tempo.
    message_time = min(0.5, 3 * box.beat.step_ms() / 1000)
    game["my_turn"] = box.beat.current == PLAYER_PATTERN
    if game["my_turn"]:
        box.beat.queue(MELODY_PATTERN)
        box.screen.text("YOUR TURN", message_time)
        return

    total = game["total"]
    if total is None:
        box.screen.text("LISTEN", message_time)
    else:
        box.screen.text("%d OF %d" % (total - len(game["notes"]), total), message_time)

    # Read the melody once. A frame can span two beat steps, so the timer may not see every step.
    pad_sounds = {box.pads.sound(n) for n in range(16)}
    notes = game["notes"]
    notes.clear()
    for step in range(COUNT_IN_STEPS, 16):
        for sound in box.beat.sounds_at(step):
            if sound in pad_sounds:
                notes.add((step, sound))
    game["total"] = len(notes)
    if len(box.beat.patterns) == 1:
        box.beat.add_empty()
        box.beat.select(MELODY_PATTERN)
    box.beat.queue(PLAYER_PATTERN)


@box.on_pad
def hit(n):
    if box.beat.playing and game["my_turn"] and box.beat.current == PLAYER_PATTERN:
        name = box.pads.sound(n)
        for step in (box.beat.step, box.beat.step + 1):     # on time, or a little early
            if (step, name) in game["notes"]:
                game["notes"].remove((step, name))
                return
