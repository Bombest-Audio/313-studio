# MIDI controller: pads send notes, knobs send controller messages. Plug the box into a computer and play any synth.
import box

FIRST_NOTE = 36                              # pad 1 sends note 36, pad 2 sends 37, ...
last_knobs = [-1, -1, -1]


@box.on_pad
def note_down(n):
    box.midi.note_on(FIRST_NOTE + n)


@box.on_release
def note_up(n):
    box.midi.note_off(FIRST_NOTE + n)


@box.every(0.05)
def send_knobs():
    values = [box.knobs.tone, box.knobs.decay, box.knobs.fx]
    for i in range(3):
        number = int(values[i] * 127)
        if number != last_knobs[i]:
            last_knobs[i] = number
            box.midi.cc(74 + i, number)
