# my_box.py: the finished game. Press PLAY. The box plays a tune, then you play it back in time.
# Wins make the tune longer, then faster, up to 180 BPM. A mistake costs a life, and you have three.
# Two players? While the beat is stopped, hit pad 2 for two players (pad 1 for one), then press PLAY.
import random
import box

LIVES = 3
HELP_LEVELS = 3                             # up to this level, the screen shows the pads while the tune plays
EARLY, LATE = 0.10, 0.25                    # about this many seconds. The box sounds a little late, so you get more time

players = 1
score, lives = [0], [0]                     # one number for each player
level = 0
tune = []                                   # (step, pad) for each note. Steps 0 to 3 are for getting ready
player = None                               # whose turn it is, or None while the box plays the tune
to_play = []                                # the notes that player still has to hit
turns = []                                  # who plays after this bar
running = won = again = can_replay = False
waiting = False                             # wait for a late note before starting the next bar
clock = 0                                   # seconds since the last step
messages = ["PRESS PLAY"]                   # shown one after another while the beat is stopped


def write_tune():
    global tune
    speedups = (min(level, 16) - 1) // 2 + max(0, level - 16)
    box.beat.tempo = min(180, 80 + 5 * speedups)
    steps, spare = [4, 8, 12], [6, 10, 14, 5, 7, 9, 11, 13]         # the easy steps come first
    for extra in range(min(level // 2, 8)):                         # 3 notes, then 4 from level 2, 5 from level 4
        steps.append(spare.pop(random.randrange(3 - extra) if extra < 3 else 0))
    pad, highest = random.randint(0, 3), min(3 + 4 * (level // 3), 15)      # the bottom row, then more rows
    tune = []
    for step in sorted(steps):
        tune.append((step, pad))
        pad = max(0, min(highest, pad + random.choice([-2, -1, 1, 2])))     # the next note is close by


def listen():                               # this bar the box plays the tune
    global player, turns, level, won, again, can_replay
    player = None
    if again:
        again = False
    else:
        if won or level == 0:               # nobody got it? Then it's the same tune again
            level += 1
            write_tune()
            can_replay = True
        won = False
        turns = [p for p in range(players) if lives[p]]
    box.screen.text("LEVEL %d" % level, 0.7)


def your_turn():                            # this bar a player plays it back
    global player, to_play
    player, to_play = turns.pop(0), list(tune)
    box.screen.text("YOUR TURN" if players == 1 else "P%d GO" % (player + 1), 1.5)


def miss():                                 # one mistake ends the turn
    global to_play
    to_play = []
    lives[player] -= 1
    box.sounds["zap"].play()
    box.screen.text(["OUT", "1 LIFE", "2 LIVES"][lives[player]], 1.5)


@box.on_step
def follow(step):
    global clock, waiting
    clock = 0
    if step == 0:                           # a new bar
        if to_play and lateness(to_play[0][0]) <= LATE:
            waiting = True
        else:
            if to_play:
                miss()
            start_bar()
    if player is None:
        for when, pad in tune:
            if when == step:
                box.sounds[box.pads.sound(pad)].play()
                box.screen.text("PAD %d" % (pad + 1) if level <= HELP_LEVELS else "LISTEN", 0.5)


def start_bar():
    global running, score, lives, level, won, turns, again, can_replay, to_play, waiting
    waiting = False
    if not running:
        running, score, lives = True, [0] * players, [LIVES] * players
        level, won, turns = 0, False, []
        again, can_replay, to_play = False, False, []
    if turns and not again:
        your_turn()
    elif any(lives):
        listen()
    else:
        box.beat.stop()


def lateness(step):                         # seconds from that step to now. Less than 0 is early
    steps = box.beat.step - step
    if steps < -8 and box.beat.step <= 1 and step >= 13:
        steps += 16
    return steps * box.beat.step_ms() / 1000 + clock


@box.on_pad
def play_back(n):
    global won
    if not to_play or lateness(to_play[0][0]) < -EARLY:
        return                              # not your turn yet, so it's just playing along
    note = to_play[0]
    if note[1] == n and -EARLY <= lateness(note[0]) <= LATE:
        to_play.pop(0)
        score[player] += 1
        if not to_play:
            won = True
            box.sounds["coin"].play()
            box.screen.text("GOT IT", 1)
            if waiting:
                start_bar()
        return
    miss()


@box.on_pad
def choose_players(n):
    global players
    if n < 2 and not box.beat.playing and not messages:
        players = n + 1
        box.screen.text(["1 PLAYER", "2 PLAYERS"][n])


@box.on_swipe("left")                       # with a hand sensor, a swipe plays the tune again, once a level
@box.on_swipe("right")
def hear_it_again():
    global again, can_replay, to_play
    if box.beat.playing and can_replay and (to_play or player is None):
        again, can_replay = True, False
        if to_play:
            score[player] -= len(tune) - len(to_play)
            to_play = []
            turns.insert(0, player)         # you get your turn back after it


@box.every(0.02)
def watch():
    global clock, running, to_play, messages, again, can_replay, waiting
    clock += 0.02
    if running and not box.beat.playing:    # everyone is out, or someone pressed PLAY
        running, to_play = False, []
        again, can_replay, waiting = False, False, False
        messages = ["GAME OVER", "SCORE %d" % score[0], "PRESS PLAY"]
        if players == 2:
            a, b = score
            messages[1:1] = ["P1 WINS" if a > b else "P2 WINS" if b > a else "A TIE"]
            messages[2] = "%d TO %d" % (a, b)
    if to_play and lateness(to_play[0][0]) > LATE:
        miss()
    if waiting and not to_play:
        start_bar()


@box.every(1.5)
def next_message():
    if messages and not box.beat.playing:
        box.screen.text(messages.pop(0), 1.5)
