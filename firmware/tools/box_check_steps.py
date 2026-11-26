# The checks box_check.py runs on a real box, and firmware/tests/test_box_check.py runs on the pretend box.
# This file runs on the box itself (CircuitPython) and on a computer, so it uses nothing that only one of them has.
#
# It drives the real engine the way a person would: pads, keys and knobs. The presses are put in where the hardware
# hands events to the engine (hw.poll), each stamped with the time it happens. On a real box everything after that
# is real: the clock, the beat, the screen, the audio path and USB MIDI. Only the switches themselves are skipped,
# so "is pad 7 wired" still needs a finger.
#
# run(engine, go) returns a list of (passed, what was checked, what it got, what it wanted).
#   go(ms, each=None)   runs the engine for ms and calls each() after every pass of its loop


def run(e, go):
    results = []
    clock = e.clock
    beat = e.beat
    queue = []                                  # (time, event): presses and releases still to come
    real_poll = e.hw.poll

    def poll(now):
        events = list(real_poll(now))
        while queue and queue[0][0] <= now:
            at, event = queue.pop(0)
            events.append(event + (at,))
        return events

    knobs = [None, None, None]                  # None = the real knob. A number = pretend it is turned to there
    real_knob = e.hw.knob
    midi = []                                   # every MIDI message the hardware took, as (status, a, b, channel)
    real_midi = e.hw.midi_send

    def knob(i):
        return real_knob(i) if knobs[i] is None else knobs[i]

    def midi_send(status, a, b, channel=1):
        real_midi(status, a, b, channel)        # raises if the message did not go out (nobody is listening)
        midi.append((status, a, b, channel))    # so only messages the hardware took are counted

    def at(ms, *event):
        queue.append((clock() + ms, event))
        queue.sort(key=lambda entry: entry[0])

    def key(name, ms, hold=60):
        at(ms, "key", name, True)
        at(ms + hold, "key", name, False)

    def pad(n, ms, hold=60):
        at(ms, "pad", n, True)
        at(ms + hold, "pad", n, False)

    def said():
        """The newest message: a takeover, or a note-line reply."""
        toast = e.toasts.current(clock())
        return toast[0] if toast else (e.toasts.note_text(clock()) or None)

    def check(name, got, want):
        results.append((got == want, name, got, want))

    def kick_row():
        return beat.pattern().get("kick", "." * 16)

    # The pretend SHIFT and LIVE presses below must not teach a box without switches that it has them, so nothing
    # is remembered while the checks run, and the box goes back to what it knew before.
    shoulders = e.soft_shoulders
    was_fitted, on_fitted = shoulders.fitted, shoulders.on_fitted
    shoulders.on_fitted = None
    e.hw.poll, e.hw.knob, e.hw.midi_send = poll, knob, midi_send
    try:
        # ---- a chain made with the keys ----
        if beat.playing:
            beat.stop()
        beat.set_chain([])
        beat.patterns[:] = [{}, {}, {}]
        beat.select(0)
        beat.tempo = 180
        at(0, "key", "PATTERN", True)
        pad(1, 100)
        pad(2, 300)
        at(500, "key", "PATTERN", False)
        go(700)
        check("chain: hold PATTERN and tap pads 2 and 3", beat.chain, [1, 2])
        check("chain: the screen says how long it is", said(), "CHN 2")
        key("PLAY", 0)
        played = []
        last = [beat.step]

        def note_bars():
            if beat.step == 0 and last[0] != 0:
                played.append(beat.current)
            last[0] = beat.step
        go(5700, note_bars)
        check("chain: the patterns play in that order", played[:4], [1, 2, 1, 2])
        at(0, "key", "PATTERN", True)
        pad(0, 100)
        at(300, "key", "PATTERN", False)
        go(500)
        check("chain: one pattern tapped turns it off", beat.chain, [])
        check("chain: the screen says so", said(), "NO CHN")
        go(1500)
        check("chain: and that pattern stays", beat.current, 0)

        # ---- a roll with LIVE held (the beat is still playing) ----
        beat.clear()
        at(0, "key", "LIVE", True)
        at(100, "pad", 0, True)
        at(1100, "pad", 0, False)
        at(1300, "key", "LIVE", False)
        go(1500)
        hits = kick_row().count("x")
        check("roll: a pad held for a second lands on step after step", hits >= 9, True)
        check("roll: the take is counted on the screen", said(), "+%d HITS" % hits)
        at(0, "key", "SHIFT", True)
        key("LIVE", 100)
        at(300, "key", "SHIFT", False)
        go(500)
        check("roll: SHIFT + LIVE undoes all of it at once", kick_row().count("x"), 0)
        at(0, "key", "LIVE", True)
        pad(0, 100, 50)
        at(700, "key", "LIVE", False)
        go(900)
        check("roll: a quick tap is one hit", kick_row().count("x"), 1)
        key("PLAY", 0)
        go(200)
        check("PLAY stops the beat", beat.playing, False)

        # ---- tap or hold a mode key ----
        beat.clear()
        key("STEP", 0, 100)
        go(300)
        check("keys: a tap stays in the mode", e.controls.mode, "STEP")
        pad(4, 0)
        go(200)
        check("keys: in STEP a pad turns that step on", kick_row()[4], "x")
        key("STEP", 0, 100)
        go(300)
        check("keys: a second tap leaves the mode", e.controls.mode, None)
        at(0, "key", "MUTE", True)
        go(450)
        check("keys: a held key is in its mode", e.controls.mode, "MUTE")
        at(0, "key", "MUTE", False)
        go(200)
        check("keys: and goes back when let go", e.controls.mode, None)

        # ---- MIDI from pads and knobs ----
        e.settings.set("midi.enabled", True)
        knobs[0] = knobs[1] = knobs[2] = 0.0
        go(200)
        del midi[:]
        pad(3, 0, 150)
        go(400)
        check("MIDI: a pad sends its note on and note off", midi, [(0x90, 39, 100, 1), (0x80, 39, 0, 1)])
        del midi[:]
        knobs[0] = 1.0
        go(150)
        knobs[1] = 0.5
        go(150)
        knobs[2] = 0.25
        go(150)
        check("MIDI: each knob sends its controller number", midi, [(0xB0, 74, 127, 1), (0xB0, 71, 64, 1), (0xB0, 91, 32, 1)])
        e.settings.set("midi.enabled", False)

        # ---- a sound's effect send ----
        check("send: the box has an echo path for sends", e.hw.send_synth is not None, True)
        e.settings.set("sounds.kick.fx", 0.6)
        pad(0, 0)
        go(300)
        playing = e.playing_notes.get("kick")
        check("send: a sound with a send plays a copy into the echo", bool(playing and playing[1]), True)
        e.settings.set("sounds.kick.fx", 0)

        # ---- temporary shoulder substitute, through the same input path as the face keys ----
        shoulders.reset()
        shoulders.fitted = False                # checked even on a box with switches, where the chords are off
        key("SOUND", 0, 120)
        key("PATTERN", 40, 120)
        go(300)
        check("chord: SOUND + PATTERN turns SHIFT on", e.controls.shift, True)
        key("SOUND", 0, 120)
        key("PATTERN", 40, 120)
        go(300)
        check("chord: SOUND + PATTERN turns SHIFT off", e.controls.shift, False)
        key("STEP", 0, 120)
        key("MUTE", 40, 120)
        go(300)
        check("chord: STEP + MUTE turns LIVE on", e.controls.live, True)
        key("STEP", 0, 120)
        key("MUTE", 40, 120)
        go(300)
        check("chord: STEP + MUTE turns LIVE off", e.controls.live, False)
    finally:
        e.hw.poll, e.hw.knob, e.hw.midi_send = real_poll, real_knob, real_midi
        shoulders.fitted, shoulders.on_fitted = was_fitted, on_fitted
        if beat.playing:
            beat.stop()
    return results
