# Rhythm game: hit the target pad to score. The next target jumps to a new pad each time. PLAY resets the score.
import box

state = {"target": 0, "score": 0}


@box.on_start
def start():
    box.beat.tempo = 100
    box.beat.play()
    box.screen.number(0, "SCORE")


@box.on_pad
def hit(n):
    if n == state["target"]:
        state["score"] += 1
        box.screen.number(state["score"], "SCORE")
        state["target"] = (state["target"] * 5 + 3) % 16   # a jump around the grid that always lands on a pad


@box.on_key
def keys(name):
    if name == "PLAY":
        state["score"] = 0
        box.screen.number(0, "SCORE")
