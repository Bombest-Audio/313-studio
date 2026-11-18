# Sending MIDI over USB, and what to do when a write fails. Pure Python: the real write is a function handed in.
# A write can fail when the computer sleeps or the cable comes out. Most messages can simply be dropped. A note off
# cannot: the synth would hold that note for ever. So lost note offs are kept and sent again until they go out.
# (Not called "midi.py": box.midi is the object teams use, and a module with that name would replace it.)
NOTE_ON = 0x90
NOTE_OFF = 0x80
CC = 0xB0
ALL_SOUND_OFF = 120          # controller numbers every synth knows: silence now,
ALL_NOTES_OFF = 123          # and let go of every note
ENDS_ALL_NOTES = (ALL_SOUND_OFF, ALL_NOTES_OFF)      # after either, no note is sounding
RETRY_MS = 250               # how often lost note offs are tried again
KEEP = 32                    # the most lost note offs kept per channel. Past that the channel gets "all notes off"


def wrote_all(written, length):
    """Did a USB write send the whole message? usb_midi's write() does not raise when the computer is not
    listening: it returns how many bytes went out. None (an older build that reports nothing) counts as sent."""
    return written is None or written >= length


class MidiOut:
    def __init__(self, write, log):
        """write(status, a, b, channel) sends one message and raises if it can't. log(text) reports trouble."""
        self._send = write
        self._log = log
        self._failed = False     # the last write failed (logged once, not once per message)
        self._lost = []          # (note, channel) for each note off that did not go out, oldest first
        self._lost_all = set()   # channels that lost more note offs than are kept
        self._wipes = {}         # channel -> how many times all notes off went out on it (see wipes())
        self._next_retry = 0

    def send(self, status, a, b, channel):
        """Send one message. Returns True if it went out.
        The order the synth sees must stay right, so a note on waits its turn: anything still owed for that note
        (its old note offs, or the channel's all notes off) goes first. If that can't go out, neither does the note
        on. A late note off arriving after the new note on would cut the note being held.
        A note off is never dropped. Team code (box.midi) sends note ons and note offs as separate calls with no
        handle on a note, so the box can't know which note a note off is for, and a short note is better than a
        stuck one. (Pads are different: the engine knows whether a pad's own note on went out.)"""
        a, b = a & 0x7F, b & 0x7F                    # a MIDI value is 0 to 127: remember exactly what goes out
        channel = ((channel - 1) & 0x0F) + 1         # and a channel is 1 to 16
        if status == NOTE_ON and b == 0:
            status = NOTE_OFF                        # MIDI's other way to end a note: it must be kept like a note off
        ok = (status != NOTE_ON or self._settle(a, channel)) and self._write(status, a, b, channel)
        if ok:
            if status == CC and a in ENDS_ALL_NOTES:
                self._notes_ended(channel)           # team code sent all notes off itself
            return True
        if status == CC and a in ENDS_ALL_NOTES:
            self._lost_all.add(channel)              # the team's own all notes off was lost: this channel is owed one
        if status == NOTE_OFF:
            if sum(1 for entry in self._lost if entry[1] == channel) < KEEP:
                self._lost.append((a, channel))      # one entry per lost note off, even for the same note
            else:
                self._lost_all.add(channel)          # this channel has too many to keep
        return False

    def wipes(self, channel):
        """How many times "all notes off" has gone out on this channel. Whoever holds a note open (the engine, for a
        pad that is down) remembers this number with it: if it has changed, that note is already over."""
        return self._wipes.get(channel, 0)

    def retry(self, now):
        """Call often. A few times a second it sends what is still owed, with nobody touching the box."""
        if not (self._lost or self._lost_all) or now < self._next_retry:
            return
        self._next_retry = now + RETRY_MS
        for channel in list(self._lost_all):
            if not self._all_notes_off(channel):
                return
        while self._lost:
            note, channel = self._lost[0]
            if not self._write(NOTE_OFF, note, 0, channel):
                return                               # still down: try again later
            self._lost.pop(0)

    def _settle(self, note, channel):
        """Send what is owed for this note before it is played again. True when nothing is owed any more."""
        if channel in self._lost_all and not self._all_notes_off(channel):
            return False
        while (note, channel) in self._lost:
            if not self._write(NOTE_OFF, note, 0, channel):
                return False
            self._lost.remove((note, channel))
        return True

    def _all_notes_off(self, channel):
        """Silence a channel that is owed more than the box kept. Both messages go out, all sound off first: all
        notes off alone leaves notes sounding while the synth's sustain pedal is down, and some simple synths only
        know all notes off."""
        if not (self._write(CC, ALL_SOUND_OFF, 0, channel) and self._write(CC, ALL_NOTES_OFF, 0, channel)):
            return False
        self._notes_ended(channel)
        self._log("MIDI is back. More note offs were lost than the box keeps, so it sent all notes off.")
        return True

    def _notes_ended(self, channel):
        """Every note on this channel has just been ended on the synth (all notes off went out, from here or from
        team code). Nothing is owed for them any more, and a pad that is still down must not send its note off
        later (the engine checks wipes())."""
        self._lost_all.discard(channel)
        self._wipes[channel] = self._wipes.get(channel, 0) + 1
        self._lost = [entry for entry in self._lost if entry[1] != channel]

    def _write(self, status, a, b, channel):
        try:
            self._send(status, a, b, channel)
            self._failed = False
            return True
        except Exception as e:  # noqa: BLE001 (hardware)
            if not self._failed:
                self._failed = True
                self._log("MIDI did not go out (%s). The box keeps playing." % e)
            return False
