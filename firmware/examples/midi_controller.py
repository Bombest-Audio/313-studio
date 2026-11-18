# MIDI controller: plug the box into a computer and play any synth.
# Switch MIDI on in the MIDI panel of 313 Studio. From then on the box itself sends a note for every pad and a
# controller message for every knob, so this file does not send those. It adds one thing: tilting the box left and
# right sends the "mod wheel", which most synths turn into a wobble.
import box

MOD_WHEEL = 1                                # controller number 1
last = -1


@box.every(0.05)
def tilt_to_wobble():
    global last
    amount = int((box.motion.tilt_x() + 1) * 63)     # tilt is -1 to 1; a controller value is 0 to 127
    if amount != last:                               # only send when it changes
        last = amount
        box.midi.cc(MOD_WHEEL, amount)
