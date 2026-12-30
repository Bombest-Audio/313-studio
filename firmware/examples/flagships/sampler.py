# my_box.py: the finished sampler. Pads 1 to 8 play sounds you record, and pads 9 to 12 are drums.
#   REC (pad 13), then a slot: counts you in, then records two seconds. REC again to call it off
#   CLEAR (pad 14), then a slot: empties it
#   PLAY (pad 15): the beat        NEXT (pad 16): the next beat. BEAT and CHOP play slots 1 and 2 for you
import box

REC, CLEAR, PLAY, NEXT = 12, 13, 14, 15     # pads count from 0 in code, so REC is pad 13 on the box
BEATS = ["BEAT", "CHOP", "DRUMS"]

armed = None                                # REC or CLEAR, from its press until you pick a slot or 5 seconds pass
time_left = 0                               # half seconds until REC or CLEAR is forgotten
slot = None                                 # the slot you are being counted in for
beats_left = 0


def sound(n):
    return box.sounds["slot%d" % (n + 1)]


@box.on_pad
def press(n):
    global armed, time_left, slot, beats_left
    if n == REC or n == CLEAR:
        calling_off = armed == n or slot is not None
        armed = None if calling_off else n
        slot = None
        if calling_off:
            box.screen.text("CANCELLED", 1)
        else:
            time_left = 10
            box.screen.text("REC WHICH?" if n == REC else "CLR WHICH?", 5)
    elif n < 8 and armed is not None:
        sound(n).stop()                     # the tap that picks a slot also plays what is in it
        if armed == REC:
            slot = n
            beats_left = 3
        else:
            sound(n).erase()
            box.screen.text("%d EMPTY" % (n + 1), 1)
        armed = None
    elif n < 8 and slot is None and not sound(n).recorded:
        box.screen.text("%d EMPTY" % (n + 1), 1)


@box.every(0.5)
def forget():                               # no slot picked? Then a later tap must not record or erase
    global armed, time_left
    time_left -= 1
    if time_left <= 0:
        armed = None


@box.every(0.6)
def count_in():                             # 3, 2, 1, then the box records. Clap or talk when it says RECORD
    global slot, beats_left
    if slot is None:
        return
    if beats_left > 0:
        box.screen.text("SLOT %d: %d" % (slot + 1, beats_left), 0.6)
        beats_left -= 1
        return
    was_playing, following = box.beat.playing, box.beat.queued
    box.beat.stop()                         # the whole box waits while it records
    sound(slot).record()                    # says RECORD 2S, then GOT CLIP or NO SOUND
    slot = None
    if following is not None:               # you pressed NEXT just before: go there now
        box.beat.select(following)
    if was_playing:
        box.beat.play()


@box.on_pad
def beat(n):
    global armed
    if n == PLAY or n == NEXT:
        if armed is not None:               # you moved on, so forget REC or CLEAR
            armed = None
            box.screen.clear()
    if n == PLAY:
        box.beat.toggle_play()
    elif n == NEXT:
        coming = box.beat.current if box.beat.queued is None else box.beat.queued
        following = (coming + 1) % len(box.beat.patterns)
        box.beat.queue(following)           # waits for the bar to end if the beat is playing
        box.screen.text(BEATS[following] if following < len(BEATS) else "BEAT %d" % (following + 1), 1)
