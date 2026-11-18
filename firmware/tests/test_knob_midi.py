"""With MIDI on, each knob sends a controller message as it turns (project.json midi.knob_cc), so the box can drive
a synth with no team code. Pads already send notes the same way (docs/box-ux.md A7).
Run from the repo root: python3 -m unittest discover -s firmware/tests -v"""
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from boxcase import BoxCase, ROOT  # noqa: E402
from box.knobcc import KnobCC  # noqa: E402

CC = 0xB0
NOTE_ON = 0x90


class KnobCCTests(unittest.TestCase):
    def test_the_first_reading_is_only_remembered(self):
        """Switching on must not send where the knobs happen to sit."""
        self.assertEqual(KnobCC().changes([0.2, 0.5, 0.9]), [])

    def test_a_knob_that_moved_reports_its_new_value_from_0_to_127(self):
        cc = KnobCC()
        cc.changes([0.0, 0.0, 0.0])
        self.assertEqual(cc.changes([1.0, 0.0, 0.0]), [(0, 127)])
        self.assertEqual(cc.changes([1.0, 0.0, 0.5]), [(2, 64)])

    def test_a_knob_that_did_not_move_reports_nothing(self):
        cc = KnobCC()
        cc.changes([0.3, 0.3, 0.3])
        self.assertEqual(cc.changes([0.3, 0.3, 0.3]), [])

    def test_a_move_too_small_to_change_the_number_reports_nothing(self):
        cc = KnobCC()
        cc.changes([0.5, 0.5, 0.5])
        self.assertEqual(cc.changes([0.501, 0.5, 0.5]), [])


class KnobsSendMidi(BoxCase):
    def midi_on(self):
        self.box.send(**{"set": "midi.enabled", "v": True})
        self.box.run(0.1)

    def ccs(self):
        return [m for m in self.hw.midi if m[0] == CC]

    def test_nothing_is_sent_while_midi_is_off(self):
        self.turn(0, 1.0)
        self.assertEqual(self.ccs(), [])

    def test_switching_midi_on_sends_nothing_until_a_knob_moves(self):
        self.turn(0, 0.7)
        self.midi_on()
        self.box.run(0.3)
        self.assertEqual(self.ccs(), [])

    def test_each_knob_sends_its_own_controller_number(self):
        self.midi_on()
        self.turn(0, 1.0)
        self.turn(1, 1.0)
        self.turn(2, 1.0)
        self.assertEqual(self.ccs(), [(CC, 74, 127, 1), (CC, 71, 127, 1), (CC, 91, 127, 1)])

    def test_a_knob_left_alone_is_sent_once(self):
        self.midi_on()
        self.turn(0, 1.0)
        self.box.run(0.5)
        self.assertEqual(self.ccs(), [(CC, 74, 127, 1)])

    def test_the_numbers_and_channel_come_from_the_project(self):
        self.box.send(**{"set": "midi.knob_cc.0", "v": 20})
        self.box.send(**{"set": "midi.channel", "v": 5})
        self.midi_on()
        self.turn(0, 1.0)
        self.assertEqual(self.ccs(), [(CC, 20, 127, 5)])

    def test_the_knobs_send_in_every_layer(self):
        """SHIFT and TEMPO change what a knob does on the box. What it sends over MIDI stays the same."""
        self.midi_on()
        self.down("SHIFT")
        self.turn(1, 1.0)
        self.up("SHIFT")
        self.key("TEMPO")
        self.turn(2, 1.0)
        self.assertEqual(self.ccs(), [(CC, 71, 127, 1), (CC, 91, 127, 1)])

    def test_a_locked_box_still_sends(self):
        self.midi_on()
        self.lock()
        self.turn(0, 1.0)
        self.assertEqual(self.ccs(), [(CC, 74, 127, 1)])


class MidiThatFails(BoxCase):
    """A USB MIDI write can fail (the computer went to sleep, the cable came out). The box must keep playing."""

    def setUp(self):
        super().setUp()
        self.box.send(**{"set": "midi.enabled", "v": True})
        self.box.run(0.1)

        def broken(status, note, velocity, channel):
            raise OSError("USB MIDI write failed")
        self.hw.midi_send = broken

    def logs(self):
        return [m["log"] for m in self.box.link.messages("log")]

    def test_a_knob_turn_does_not_stop_the_box(self):
        self.turn(0, 1.0)
        self.key("PLAY")
        self.box.run(0.6)
        self.assertGreater(self.engine.beat.step, 0)

    def test_a_pad_press_does_not_stop_the_box(self):
        self.pad(0)
        self.assertEqual(len(self.hw.played), 1)

    def test_the_failure_is_logged_once_not_on_every_message(self):
        for v in (0.2, 0.4, 0.6, 0.8):
            self.turn(0, v)
        self.assertEqual(len([t for t in self.logs() if "MIDI" in t]), 1)


class MidiComesBack(BoxCase):
    """A note off lost while writes failed would leave the synth holding that note for ever."""

    def test_the_first_message_after_a_failure_is_all_notes_off(self):
        self.box.send(**{"set": "midi.enabled", "v": True})
        self.box.run(0.1)
        real = self.hw.midi_send
        self.hw.press_pad(0)                       # the note on gets through
        self.box.run(0.05)

        def broken(status, note, velocity, channel):
            raise OSError("USB MIDI write failed")
        self.hw.midi_send = broken
        self.hw.release_pad(0)                     # the note off is lost
        self.box.run(0.05)
        self.hw.midi_send = real
        self.pad(1)                                # MIDI works again
        self.assertEqual(self.hw.midi[:3], [(NOTE_ON, 36, 100, 1), (CC, 123, 0, 1), (NOTE_ON, 37, 100, 1)])


TEAM_MIDI = """import box


@box.on_pad
def hit(n):
    box.midi.note_on(60)
"""


class TeamMidiThatFails(BoxCase):
    MY_BOX = TEAM_MIDI

    def test_a_failed_write_does_not_pause_the_teams_hook(self):
        """The fault is the cable, not their code: no error line, and the hook runs again on the next press."""
        calls = []

        def broken(status, note, velocity, channel):
            calls.append(note)
            raise OSError("USB MIDI write failed")
        self.hw.midi_send = broken
        self.pad(0)
        self.pad(1)
        self.assertEqual(len(calls), 2)            # the hook ran, and tried to send, on both presses
        self.assertEqual(self.box.link.messages("err"), [])


with open(os.path.join(ROOT, "examples", "midi_controller.py")) as f:
    MIDI_STARTER = f.read()


class MidiStarter(BoxCase):
    """The MIDI controller starting point runs with MIDI on. Each press and each turn must go out once."""
    MY_BOX = MIDI_STARTER

    def test_one_pad_press_is_one_note_and_one_turn_is_one_message(self):
        self.box.send(**{"set": "midi.enabled", "v": True})
        self.box.run(0.1)
        self.pad(0)
        self.turn(0, 1.0)
        self.box.run(0.3)
        self.assertEqual([m for m in self.hw.midi if m[0] == NOTE_ON], [(NOTE_ON, 36, 100, 1)])
        self.assertEqual([m for m in self.hw.midi if m[0] == CC and m[1] == 74], [(CC, 74, 127, 1)])


if __name__ == "__main__":
    unittest.main()
