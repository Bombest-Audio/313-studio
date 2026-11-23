# MIDI controller: plug the box into a computer and play any synth.
# This starting point turns MIDI on (see the MIDI page). The box sends a note for every pad and a controller
# message for every knob, so this file does not send those. The pads also play quietly on the box itself.
# This file adds one thing: tilt the box either way to send the "mod wheel", which most synths turn into a wobble.
import box

MOD_WHEEL = 1                                # controller number 1
last = [-1]                                  # the last value we sent


@box.every(0.05)
def tilt_to_wobble():
    amount = min(127, int(abs(box.motion.tilt_x()) * 127))   # flat is 0, a full tilt either way is 127
    if amount != last[0]:                                    # only send when it changes
        last[0] = amount
        box.midi.cc(MOD_WHEEL, amount)
