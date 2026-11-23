# Rhythm game: the screen shows a pad. Hit it before the bar ends to score a point.
# Every new bar of the beat brings a new target. A wrong pad shows the target again.
# PLAY stops or starts the beat, and the score starts again from 0.
import box
import random

game = {"target": 0, "scored": False, "score": 0, "step": -1}


def new_target():
    game["target"] = random.randint(0, 15)              # pads are 0 to 15, from the bottom left
    game["scored"] = False
    box.screen.text("HIT PAD %d" % (game["target"] + 1), 60)   # stays up until the next message


@box.on_start
def start():
    box.beat.play()
    new_target()


@box.on_pad
def hit(n):
    if not box.beat.playing or game["scored"]:
        return                                          # you got this one: wait for the next bar
    if n == game["target"]:
        game["scored"] = True
        game["score"] += 1
        box.screen.number(game["score"], "SCORE")
    else:
        box.screen.text("TRY PAD %d" % (game["target"] + 1), 60)


@box.every(0.02)
def follow_the_beat():
    step = box.beat.step                                # 0 to 15, the step the beat is playing now
    if step < game["step"]:                             # it went back to the start: a new bar
        new_target()
    game["step"] = step


@box.on_key
def keys(name):
    if name == "PLAY":
        game["score"] = 0
        game["step"] = box.beat.step
        new_target()
