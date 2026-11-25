# my_box.py: your team's code. Pads 1 to 12 are dry sounds, and the beat plays them too.
# Pads 13, 14 and 15 switch the effect, then play your last sound again so you hear the change.
import box


@box.on_pad
def pad_hit(n):                     # n is 0-15, from the bottom-left pad
    if n == 15:
        box.screen.text("DROP!")
        box.beat.next_pattern()


last = None                         # the last dry sound you played


@box.on_pad
def remember(n):
    global last
    if n < 12 and box.pads.sound(n):
        last = box.pads.sound(n)


def again(word):                    # show a word and play the last dry sound through the effect
    box.screen.text(word)
    name = last or box.pads.sound(0)
    if name:
        box.sounds[name].play()


@box.on_pad
def dry(n):
    if n == 12:
        box.effects.set(drive=0, lofi=0, echo=0, repeats=0, time=0.45)
        again("DRY")


@box.on_pad
def crunch(n):                      # drive and lofi go from 0 to 1
    if n == 13:
        box.effects.set(drive=0.5, lofi=0.6, echo=0, repeats=0, time=0.45)
        again("CRUNCH")


@box.on_pad
def space(n):                       # echo is how loud, repeats is how many, time is seconds between them
    if n == 14:
        box.effects.set(drive=0, lofi=0, echo=0.35, repeats=0.5, time=0.45)
        again("SPACE")
