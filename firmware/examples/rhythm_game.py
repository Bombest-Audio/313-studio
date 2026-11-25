# Melody game: the box plays a melody, then you play it back in time.
# LISTEN: the pads on the screen light up as the melody plays.
# YOUR TURN: play the same pads, in the same rhythm. Then the screen shows how many you got.
# The melody is pattern 1 on the Beat page. Stop the beat to change it. Start it on step 5 or later:
# steps 1 to 4 are the count-in. Pattern 2 plays while it is your turn.
import box

game = {"step": 99, "my_turn": True, "notes": set(), "total": 0}


@box.on_start
def start():
    box.beat.play()


@box.every(0.02)
def follow_the_beat():
    step = box.beat.step                        # 0 to 15, the step the beat is playing now
    if not box.beat.playing:
        game["step"] = 99                       # PLAY starts the game again, with LISTEN
        game["my_turn"] = True
        game["notes"] = set()
        game["total"] = 0
    elif step != game["step"]:
        if step < game["step"]:                 # the beat went back to the start: a new bar
            new_bar()
        game["step"] = step
        if not game["my_turn"]:
            remember(step)


def new_bar():
    if game["my_turn"]:
        box.beat.select(0)                      # pattern 1
        if game["total"]:
            got = game["total"] - len(game["notes"])
            box.screen.text("%d OF %d" % (got, game["total"]), 0.5)
        else:
            box.screen.text("LISTEN", 0.5)
        game["notes"] = set()
    else:
        box.beat.select(1)                      # pattern 2
        box.screen.text("YOUR TURN", 0.5)
        game["total"] = len(game["notes"])
    game["my_turn"] = not game["my_turn"]


def remember(step):
    for n in range(16):
        name = box.pads.sound(n)
        if step > 3 and box.beat.is_on(name, step):
            game["notes"].add((step, name))


@box.on_pad
def hit(n):
    if game["my_turn"]:
        name = box.pads.sound(n)
        for step in (box.beat.step, box.beat.step + 1):     # on time, or a little early
            if (step, name) in game["notes"]:
                game["notes"].remove((step, name))          # got it: what is left was missed
                return
