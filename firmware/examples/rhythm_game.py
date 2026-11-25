# my_box.py: a melody game. LISTEN: the pads light up as the tune plays. YOUR TURN: play it back.
# The tune is pattern 1 on the Beat page. Steps 1 to 4 are the count-in, so start the tune on step 5.
import box


@box.on_pad
def pad_hit(n):                     # n is 0-15, from the bottom-left pad
    if n == 15:
        box.screen.text("DROP!")
        box.beat.next_pattern()


game = {"step": -1, "my_turn": False, "notes": set(), "total": None}


@box.every(0.02)
def follow_the_beat():
    step = box.beat.step            # 0 to 15, or -1 just after PLAY
    if not box.beat.playing or step < 0:
        game["step"], game["my_turn"], game["total"] = -1, False, None
        return
    if game["step"] < 0 or step < game["step"]:
        new_bar()                   # the beat went back to step 1
    game["step"] = step


def new_bar():
    seconds = min(0.5, 3 * box.beat.step_ms() / 1000)     # gone before the tune starts
    game["my_turn"] = box.beat.current == 1
    if game["my_turn"]:
        box.beat.queue(0)           # pattern 1 comes back after your turn
        box.screen.text("YOUR TURN", seconds)
        return
    total = game["total"]
    box.screen.text("LISTEN" if total is None else "%d OF %d" % (total - len(game["notes"]), total), seconds)
    on_pads = [box.pads.sound(n) for n in range(16)]
    game["notes"] = set()           # the tune: steps 5 to 16 of pattern 1
    for step in range(4, 16):
        game["notes"].update((step, name) for name in box.beat.sounds_at(step) if name in on_pads)
    game["total"] = len(game["notes"])
    if len(box.beat.patterns) == 1:
        box.beat.add_empty()        # pattern 2, for your turn: only the count-in
        for step in range(4):
            box.beat.set_step(on_pads[0], step, True)
        box.beat.select(0)
    box.beat.queue(1)


@box.on_key
def restart(name):
    if name == "PLAY" and box.beat.current == 1:
        box.beat.select(0)          # PLAY always starts with LISTEN


@box.on_pad
def play_back(n):
    if game["my_turn"] and box.beat.current == 1:
        name = box.pads.sound(n)
        for step in (box.beat.step, box.beat.step + 1):     # on time, or a little early
            if (step, name) in game["notes"]:
                game["notes"].remove((step, name))          # got it: what is left was missed
                return
