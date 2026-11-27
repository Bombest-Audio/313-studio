# my_box.py: a melody game. LISTEN: the pads light up as the tune plays. YOUR TURN: play it back.
# The tune is pattern 1 on the Beat page. Steps 1 to 4 are the count-in, so start the tune on step 5.
import box


@box.on_pad
def pad_hit(n):                     # n is 0-15, from the bottom-left pad
    if n == 15:
        box.screen.text("DROP!")
        box.beat.next_pattern()


game = {"step": -1, "pattern": 0, "notes": set(), "total": None}


@box.every(0.02)
def follow_the_beat():
    step = box.beat.step            # 0 to 15, or -1 just after PLAY
    if not box.beat.playing or step < 0:
        game["step"], game["total"] = -1, None
        if box.beat.playing and box.beat.current != 0:
            box.beat.select(0)
        return
    if game["step"] < 0:
        new_bar(0)
    elif step < game["step"]:
        new_bar(1 - game["pattern"])
    elif box.beat.current != game["pattern"]:   # DROP changed the selected pattern mid-bar
        box.beat.select(game["pattern"])
        box.beat.queue(1 - game["pattern"])
    game["step"] = step


def new_bar(pattern):
    game["pattern"] = pattern
    if box.beat.current != pattern:
        box.beat.select(pattern)
    seconds = min(0.5, 3 * box.beat.step_ms() / 1000)     # gone before the tune starts
    if pattern == 1:
        box.beat.queue(0)
        box.screen.text("YOUR TURN", seconds)
        return
    total, notes = game["total"], game["notes"]
    box.screen.text("LISTEN" if total is None else "%d OF %d" % (total - len(notes), total), seconds)
    on_pads = {box.pads.sound(n) for n in range(16)}
    notes.clear()
    for step in range(4, 16):       # remember the whole tune, even if a timer misses a step
        notes.update((step, name) for name in box.beat.sounds_at(step) if name in on_pads)
    game["total"] = len(notes)
    if len(box.beat.patterns) == 1:
        box.beat.add_empty()
        count_in = box.pads.sound(0)
        if count_in is not None:
            for step in range(4):
                box.beat.set_step(count_in, step, True)
        box.beat.select(0)
    box.beat.queue(1)


@box.on_key
def restart(name):
    if name == "PLAY":
        follow_the_beat()


@box.on_pad
def play_back(n):
    if not box.beat.playing:
        return
    follow_the_beat()
    if game["pattern"] == 1:
        name = box.pads.sound(n)
        for step in (box.beat.step, box.beat.step + 1):   # on time, or a little early
            if (step, name) in game["notes"]:
                game["notes"].remove((step, name))
                return
