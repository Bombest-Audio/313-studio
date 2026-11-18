"""With MIDI on, each knob sends a controller message as it turns (project.json midi.knob_cc), so the box can drive
a synth with no team code. Pads already send notes the same way (docs/box-ux.md A7).
Run from the repo root: python3 -m unittest discover -s firmware/tests -v"""
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from boxcase import BoxCase, ROOT  # noqa: E402
from box.knobcc import KnobCC  # noqa: E402
from box.midiout import MidiOut, wrote_all  # noqa: E402

CC = 0xB0
NOTE_ON = 0x90
NOTE_OFF = 0x80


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

    def test_a_forgotten_knob_is_reported_again_even_if_it_has_not_moved(self):
        """The engine forgets a knob whose message did not go out, so it is tried again."""
        cc = KnobCC()
        cc.changes([0.0, 0.0, 0.0])
        self.assertEqual(cc.changes([1.0, 0.0, 0.0]), [(0, 127)])
        cc.forget(0)
        self.assertEqual(cc.changes([1.0, 0.0, 0.0]), [(0, 127)])
        self.assertEqual(cc.changes([1.0, 0.0, 0.0]), [])

    def test_a_move_too_small_to_change_the_number_reports_nothing(self):
        cc = KnobCC()
        cc.changes([0.5, 0.5, 0.5])
        self.assertEqual(cc.changes([0.501, 0.5, 0.5]), [])


class KnobNumbers(BoxCase):
    """Controller numbers 120 to 127 are MIDI's "channel mode" messages. 123 is all notes off: a knob on it would
    cut every held note each time it moved. A knob may only use 0 to 119."""

    def knob_cc(self):
        return self.engine.project["midi"]["knob_cc"]

    def test_the_app_can_not_put_a_knob_on_a_channel_mode_number(self):
        for number in (120, 123, 127):
            with self.subTest(number=number):
                self.box.send(**{"set": "midi.knob_cc.0", "v": number})
                ack = self.box.link.messages("ack")[-1]
                self.assertFalse(ack["ok"])
                self.assertIn("0 to 119", ack["error"])
                self.assertEqual(self.knob_cc()[0], 74)

    def test_119_is_the_highest_number_a_knob_can_use(self):
        self.box.send(**{"set": "midi.knob_cc.0", "v": 119})
        self.assertTrue(self.box.link.messages("ack")[-1]["ok"])
        self.assertEqual(self.knob_cc()[0], 119)

    def test_a_project_file_with_such_a_number_keeps_its_other_knobs(self):
        """A file saved before this rule may have one knob on 123. Only that knob goes back to its default."""
        from box import project as projectmod
        project, errors = projectmod.load('{"sounds": {"beep": {}}, "midi": {"knob_cc": [20, 123, 7]}}')
        self.assertEqual(project["midi"]["knob_cc"], [20, 71, 7])
        self.assertTrue(any("0 to 119" in e and "DECAY" in e for e in errors), errors)

    def test_a_knob_list_of_the_wrong_shape_goes_back_to_all_three_defaults(self):
        from box import project as projectmod
        for bad in ("[1, 2]", '"x"', "[1, 2, 3, 4]"):
            with self.subTest(bad=bad):
                project, errors = projectmod.load('{"sounds": {"beep": {}}, "midi": {"knob_cc": %s}}' % bad)
                self.assertEqual(project["midi"]["knob_cc"], [74, 71, 91])
                self.assertTrue(errors)


class PadNotes(BoxCase):
    """A pad's note off must match the note on that really went out: same note, same channel, and only if it did."""

    def setUp(self):
        super().setUp()
        self.box.send(**{"set": "midi.enabled", "v": True})
        self.box.run(0.1)

    def test_a_pad_whose_note_on_failed_sends_no_note_off(self):
        """Two pads on one note. B's note on is lost. B's release must not end the note A is still holding."""
        self.box.send(**{"set": "midi.pad_notes.2", "v": 36})        # pad 3 sends the same note as pad 1
        real = self.hw.midi_send
        self.hw.press_pad(0)                       # A: note on goes out
        self.box.run(0.05)

        def broken(status, note, velocity, channel):
            raise OSError("USB MIDI write failed")
        self.hw.midi_send = broken
        self.hw.press_pad(2)                       # B: note on is lost
        self.box.run(0.05)
        self.hw.midi_send = real
        self.hw.release_pad(2)                     # B comes up: nothing to end
        self.box.run(0.3)
        self.assertEqual(self.hw.midi, [(NOTE_ON, 36, 100, 1)])
        self.hw.release_pad(0)
        self.box.run(0.05)
        self.assertEqual(self.hw.midi, [(NOTE_ON, 36, 100, 1), (NOTE_OFF, 36, 0, 1)])

    def test_the_note_off_uses_the_note_and_channel_the_note_on_used(self):
        """The app can change them while the pad is down."""
        self.hw.press_pad(0)
        self.box.run(0.05)
        self.box.send(**{"set": "midi.channel", "v": 5})
        self.box.send(**{"set": "midi.pad_notes.0", "v": 60})
        self.hw.release_pad(0)
        self.box.run(0.05)
        self.assertEqual(self.hw.midi, [(NOTE_ON, 36, 100, 1), (NOTE_OFF, 36, 0, 1)])

    def test_a_pad_held_through_all_notes_off_sends_no_note_off_afterwards(self):
        """All notes off ended the held pad's note on the synth. Its release must not cut a note that another pad
        has started at that pitch since."""
        self.box.send(**{"set": "midi.pad_notes.2", "v": 36})        # pad 3 sends the same note as pad 1
        real = self.hw.midi_send
        self.hw.press_pad(0)                       # held all the way through
        self.box.run(0.05)

        def broken(status, note, velocity, channel):
            raise OSError("USB MIDI write failed")
        self.hw.midi_send = broken
        for note in range(70, 110):                # more lost note offs than the box keeps
            self.engine.midi_out.send(NOTE_OFF, note, 0, 1)
        self.hw.midi_send = real
        self.box.run(0.6)                          # all notes off goes out
        self.hw.press_pad(2)                       # the same pitch, started fresh
        self.box.run(0.05)
        self.hw.release_pad(0)                     # the old pad comes up
        self.box.run(0.05)
        self.assertEqual(self.hw.midi, [(NOTE_ON, 36, 100, 1), (CC, 120, 0, 1), (CC, 123, 0, 1), (NOTE_ON, 36, 100, 1)])

    def test_a_pad_pressed_while_midi_was_off_sends_no_note_off_when_it_is_switched_on(self):
        self.box.send(**{"set": "midi.enabled", "v": False})
        self.hw.press_pad(0)
        self.box.run(0.05)
        self.box.send(**{"set": "midi.enabled", "v": True})
        self.hw.release_pad(0)
        self.box.run(0.05)
        self.assertEqual(self.hw.midi, [])


class WroteAll(unittest.TestCase):
    """usb_midi's write() does not raise when the computer is not listening. It returns how many bytes went out
    (3 for a whole message on the box, measured Nov 18). Fewer than asked means the message did not go out."""

    def test_every_byte_written_is_a_sent_message(self):
        self.assertTrue(wrote_all(3, 3))

    def test_no_bytes_written_is_a_failed_send(self):
        self.assertFalse(wrote_all(0, 3))

    def test_part_of_a_message_is_a_failed_send(self):
        self.assertFalse(wrote_all(2, 3))

    def test_a_port_that_reports_nothing_is_taken_at_its_word(self):
        """Older builds return None from write(). There is nothing to check, so it counts as sent."""
        self.assertTrue(wrote_all(None, 3))


class MidiOutLimit(unittest.TestCase):
    """midiout.MidiOut on its own, with a port that can be broken and mended."""

    def setUp(self):
        self.sent, self.logs, self.broken = [], [], False

        def write(status, a, b, channel):
            if self.broken:
                raise OSError("down")
            self.sent.append((status, a, b, channel))
        self.out = MidiOut(write, self.logs.append)

    def test_a_port_that_is_not_there_is_a_failed_send_and_is_said_once(self):
        """hw.midi_send raises when the box has no USB MIDI port. Nothing must look as if it went out."""
        self.broken = True
        self.assertFalse(self.out.send(NOTE_ON, 60, 100, 1))
        self.assertFalse(self.out.send(CC, 74, 5, 1))
        self.assertEqual(len(self.logs), 1)
        self.assertEqual(self.sent, [])

    def test_a_note_on_with_no_velocity_is_a_note_off_and_is_kept_like_one(self):
        """MIDI lets a note be ended with a note on at velocity 0. Team code can send that: box.midi.note_on(60, 0)."""
        self.out.send(NOTE_ON, 60, 100, 1)
        self.broken = True
        self.out.send(NOTE_ON, 60, 0, 1)           # the note's ending is lost
        self.broken = False
        self.out.retry(1000)
        self.assertEqual(self.sent, [(NOTE_ON, 60, 100, 1), (NOTE_OFF, 60, 0, 1)])

    def test_a_team_note_off_for_a_note_on_that_never_went_out_ends_nothing(self):
        """Two notes are held at pitch 60. One real note off is lost. Then team code sends a note on and its note
        off, both lost. Only one note really ended, so only one note off may go out when MIDI returns."""
        self.out.send(NOTE_ON, 60, 100, 1)
        self.out.send(NOTE_ON, 60, 100, 1)
        self.broken = True
        self.out.send(NOTE_OFF, 60, 0, 1)                       # a real note off, lost and kept
        self.out.send(NOTE_ON, 60, 100, 1, paired=True)         # team code: never reached the synth
        self.out.send(NOTE_OFF, 60, 0, 1, paired=True)          # so this has nothing to end
        self.broken = False
        self.out.retry(1000)
        self.assertEqual(self.sent, [(NOTE_ON, 60, 100, 1), (NOTE_ON, 60, 100, 1), (NOTE_OFF, 60, 0, 1)])

    def test_a_team_note_off_ends_the_newest_note_on_that_did_go_out(self):
        """The first note on failed, the second went out. The note off belongs to the one that sounds."""
        self.broken = True
        self.out.send(NOTE_ON, 60, 100, 1, paired=True)
        self.broken = False
        self.out.send(NOTE_ON, 60, 100, 1, paired=True)
        self.out.send(NOTE_OFF, 60, 0, 1, paired=True)
        self.assertEqual(self.sent, [(NOTE_ON, 60, 100, 1), (NOTE_OFF, 60, 0, 1)])

    def test_a_team_note_off_is_sent_while_any_of_its_note_ons_is_sounding(self):
        """The same pitch started twice: the first went out, the second did not. Which one a note off belongs to
        can't be known, so while one is sounding the note off is sent. A held note is worse than a short one."""
        self.out.send(NOTE_ON, 60, 100, 1, paired=True)
        self.broken = True
        self.out.send(NOTE_ON, 60, 100, 1, paired=True)
        self.broken = False
        self.out.send(NOTE_OFF, 60, 0, 1, paired=True)          # ends the one that sounds, straight away
        self.assertEqual(self.sent, [(NOTE_ON, 60, 100, 1), (NOTE_OFF, 60, 0, 1)])
        self.out.send(NOTE_OFF, 60, 0, 1, paired=True)          # the other never sounded: nothing to end
        self.assertEqual(self.sent, [(NOTE_ON, 60, 100, 1), (NOTE_OFF, 60, 0, 1)])

    def test_a_team_note_off_with_no_note_on_before_it_is_still_sent(self):
        """Team code may send note offs on their own, to make sure nothing is left sounding."""
        self.out.send(NOTE_OFF, 60, 0, 1, paired=True)
        self.assertEqual(self.sent, [(NOTE_OFF, 60, 0, 1)])

    def test_however_many_team_note_ons_were_lost_none_of_their_note_offs_is_sent(self):
        """Team code that starts one note over and over while MIDI is down: nothing reached the synth, so nothing
        is ended, whether it was two note ons or twenty."""
        self.broken = True
        for _ in range(20):
            self.out.send(NOTE_ON, 60, 100, 1, paired=True)
        self.broken = False
        for _ in range(20):
            self.out.send(NOTE_OFF, 60, 0, 1, paired=True)
        self.assertEqual(self.sent, [])

    def test_after_all_notes_off_the_teams_old_note_off_ends_nothing(self):
        """All notes off (sent by the box here, after too many lost note offs) ended the team's note. With nothing
        new sounding at that pitch, its note off arriving later has nothing to end and is not sent."""
        self.out.send(NOTE_ON, 60, 100, 1, paired=True)         # the team's note is sounding
        self.broken = True
        for note in range(70, 110):                             # more lost note offs than the box keeps
            self.out.send(NOTE_OFF, note, 0, 1)
        self.broken = False
        self.out.retry(1000)                                    # all sound off and all notes off go out
        self.out.send(NOTE_OFF, 60, 0, 1, paired=True)          # the team's old note off
        self.assertEqual(self.sent, [(NOTE_ON, 60, 100, 1), (CC, 120, 0, 1), (CC, 123, 0, 1)])

    def test_once_a_new_note_sounds_at_that_pitch_a_team_note_off_is_sent_again(self):
        """The same, but a pad has started pitch 60 since. Now the box can't know which note the team means, and a
        note off it swallowed would leave a note sounding that the team asked to end. So it is sent."""
        self.out.send(NOTE_ON, 60, 100, 1, paired=True)
        self.out.send(CC, 123, 0, 1, paired=True)               # the team ends everything
        self.out.send(NOTE_ON, 60, 100, 1)                      # a pad starts the same pitch
        self.out.send(NOTE_OFF, 60, 0, 1, paired=True)
        self.assertEqual(self.sent[-1], (NOTE_OFF, 60, 0, 1))
        self.assertEqual(self.out._team, {})                    # and nothing stale is left for that pitch

    def test_a_new_note_also_clears_what_was_known_about_a_lost_team_note_on(self):
        self.broken = True
        self.out.send(NOTE_ON, 60, 100, 1, paired=True)         # never reached the synth
        self.broken = False
        self.out.send(NOTE_ON, 60, 100, 1)                      # a pad plays that pitch
        self.out.send(NOTE_OFF, 60, 0, 1, paired=True)          # ambiguous now: sent
        self.assertEqual(self.sent, [(NOTE_ON, 60, 100, 1), (NOTE_OFF, 60, 0, 1)])

    def test_team_code_sending_all_notes_off_itself_counts_the_same(self):
        """box.midi.cc(123, 0) is all notes off too, and 120 (all sound off) is the same: the team's note is over,
        so its later note off ends nothing, and a pad held through it sends no note off either (wipes)."""
        for number in (123, 120):
            with self.subTest(controller=number):
                self.setUp()
                self.out.send(NOTE_ON, 60, 100, 1, paired=True)     # the team's note
                self.out.send(CC, number, 0, 1, paired=True)        # the team ends everything
                self.out.send(NOTE_OFF, 60, 0, 1, paired=True)      # the team's old note off
                self.assertEqual(self.sent, [(NOTE_ON, 60, 100, 1), (CC, number, 0, 1)])
                self.assertEqual(self.out.wipes(1), 1)

    def test_all_notes_off_from_team_code_that_did_not_go_out_is_sent_when_midi_returns(self):
        """Team code may end its notes with all notes off and nothing else. If that is lost, the notes hold."""
        self.out.send(NOTE_ON, 60, 100, 1, paired=True)
        self.broken = True
        self.out.send(CC, 123, 0, 1, paired=True)
        self.broken = False
        self.out.retry(1000)
        self.assertEqual(self.sent, [(NOTE_ON, 60, 100, 1), (CC, 120, 0, 1), (CC, 123, 0, 1)])

    def test_numbers_are_brought_into_midi_range_before_anything_is_remembered(self):
        """A MIDI note is 0 to 127. Team code can pass 188, which goes out as 60. What is remembered about the
        note must be about 60 too, or its lost note off is not sent before the next note on at 60."""
        self.out.send(NOTE_ON, 188, 100, 1)
        self.broken = True
        self.out.send(NOTE_OFF, 188, 0, 1)                      # lost
        self.broken = False
        self.out.send(NOTE_ON, 60, 100, 1)                      # the same note: the lost note off goes first
        self.assertEqual(self.sent, [(NOTE_ON, 60, 100, 1), (NOTE_OFF, 60, 0, 1), (NOTE_ON, 60, 100, 1)])

    def test_nothing_is_kept_about_a_team_note_once_it_has_ended(self):
        """The box has little memory. A note that was played and ended, or lost and ended, leaves nothing behind."""
        for note in range(128):
            self.out.send(NOTE_ON, note, 100, 1, paired=True)
            self.out.send(NOTE_OFF, note, 0, 1, paired=True)
        self.broken = True
        self.out.send(NOTE_ON, 60, 100, 2, paired=True)
        self.broken = False
        self.out.send(NOTE_OFF, 60, 0, 2, paired=True)
        self.assertEqual(self.out._team, {})

    def test_ending_notes_with_all_notes_off_over_and_over_stays_small(self):
        """Team code may never send a single note off, only all notes off. What the box remembers is at most one
        small count per pitch, however many times it happens."""
        for _ in range(50):
            for note in range(128):
                self.out.send(NOTE_ON, note, 100, 1, paired=True)
            self.out.send(CC, 123, 0, 1, paired=True)
        self.assertLessEqual(len(self.out._team), 128)
        self.assertLessEqual(max(sum(counts) for counts in self.out._team.values()), 8)

    def test_a_note_off_at_another_pitch_is_still_sent_after_all_notes_off(self):
        """Team code may send note offs on their own to make sure a voice is silent. Ending pitch 60 with all
        notes off must not swallow a later note off for pitch 61."""
        self.out.send(NOTE_ON, 60, 100, 1, paired=True)
        self.out.send(CC, 123, 0, 1, paired=True)
        self.out.send(NOTE_OFF, 61, 0, 1, paired=True)
        self.assertEqual(self.sent[-1], (NOTE_OFF, 61, 0, 1))

    def test_recovery_uses_all_sound_off_as_well_so_a_held_sustain_pedal_can_not_keep_notes_going(self):
        """All notes off (123) leaves notes sounding while the synth's sustain pedal is down. All sound off (120)
        does not. Recovery sends both, 120 first."""
        self.broken = True
        for note in range(40):
            self.out.send(NOTE_OFF, note, 0, 1)
        self.broken = False
        self.out.retry(1000)
        self.assertEqual(self.sent, [(CC, 120, 0, 1), (CC, 123, 0, 1)])

    def test_the_limit_on_kept_note_offs_is_per_channel(self):
        """32 lost on channel 1 must not push channel 2 into all notes off for its single lost note off."""
        self.broken = True
        for note in range(32):
            self.out.send(NOTE_OFF, note, 0, 1)
        self.out.send(NOTE_OFF, 60, 0, 2)
        self.broken = False
        self.out.retry(1000)
        self.assertEqual(len(self.sent), 33)
        self.assertIn((NOTE_OFF, 60, 0, 2), self.sent)
        self.assertEqual([m for m in self.sent if m[0] == CC], [])

    def test_only_the_channel_that_overflowed_gets_all_notes_off(self):
        self.broken = True
        for note in range(40):
            self.out.send(NOTE_OFF, note, 0, 1)
        self.out.send(NOTE_OFF, 60, 0, 2)
        self.broken = False
        self.out.retry(1000)
        self.assertEqual(sorted(self.sent), [(NOTE_OFF, 60, 0, 2), (CC, 120, 0, 1), (CC, 123, 0, 1)])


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
    """What happens to messages lost while writes failed, once MIDI works again."""

    def setUp(self):
        super().setUp()
        self.box.send(**{"set": "midi.enabled", "v": True})
        self.box.run(0.1)
        self.real = self.hw.midi_send

    def unplug(self):
        def broken(status, note, velocity, channel):
            raise OSError("USB MIDI write failed")
        self.hw.midi_send = broken

    def plug_in(self):
        self.hw.midi_send = self.real

    def test_a_lost_note_off_is_sent_again_with_nobody_touching_the_box(self):
        """Otherwise the synth holds that note for ever."""
        self.hw.press_pad(0)                       # the note on gets through
        self.box.run(0.05)
        self.unplug()
        self.hw.release_pad(0)                     # the note off is lost
        self.box.run(0.05)
        self.plug_in()
        self.box.run(0.6)                          # no pad, no knob: the box sends it by itself
        self.assertEqual(self.hw.midi, [(NOTE_ON, 36, 100, 1), (NOTE_OFF, 36, 0, 1)])

    def test_the_lost_note_off_goes_to_the_channel_the_note_was_on(self):
        """The app can change the channel while the cable is out."""
        self.hw.press_pad(0)
        self.box.run(0.05)
        self.unplug()
        self.hw.release_pad(0)
        self.box.run(0.05)
        self.box.send(**{"set": "midi.channel", "v": 5})
        self.plug_in()
        self.box.run(0.6)
        self.assertEqual(self.hw.midi, [(NOTE_ON, 36, 100, 1), (NOTE_OFF, 36, 0, 1)])

    def test_only_the_lost_note_is_let_go_and_other_held_notes_keep_sounding(self):
        self.hw.press_pad(0)
        self.hw.press_pad(2)                       # two notes held (pads in different halves, so no roll-off)
        self.box.run(0.05)
        self.unplug()
        self.hw.release_pad(0)                     # only this note off is lost
        self.box.run(0.05)
        self.plug_in()
        self.box.run(0.6)
        self.assertEqual([m for m in self.hw.midi if m[0] != NOTE_ON], [(NOTE_OFF, 36, 0, 1)])

    def test_a_note_played_again_gets_its_lost_note_off_first(self):
        """Some synths stack a note that is played twice. Every note on must be matched by its own note off."""
        self.hw.press_pad(0)
        self.box.run(0.05)
        self.unplug()
        self.hw.release_pad(0)                     # this note off is lost
        self.box.run(0.05)
        self.plug_in()
        self.hw.press_pad(0)                       # played again before the box got to send the old note off
        self.box.run(0.6)                          # held: nothing ends the new note
        self.hw.release_pad(0)
        self.box.run(0.1)
        self.assertEqual(self.hw.midi, [(NOTE_ON, 36, 100, 1), (NOTE_OFF, 36, 0, 1),
                                        (NOTE_ON, 36, 100, 1), (NOTE_OFF, 36, 0, 1)])

    def test_a_note_on_never_overtakes_its_own_lost_note_off(self):
        """MIDI flickers: the old note off fails once more, then writes work. The new note on must not go out
        ahead of it, or the old note off would arrive later and cut the note being held."""
        self.hw.press_pad(0)
        self.box.run(0.05)
        self.unplug()
        self.hw.release_pad(0)                     # this note off is lost
        self.box.run(0.05)
        real, failures = self.real, [1]

        def fails_once(status, note, velocity, channel):
            if failures:
                failures.pop()
                raise OSError("USB MIDI write failed")
            real(status, note, velocity, channel)
        self.hw.midi_send = fails_once
        self.hw.press_pad(0)                       # the old note off is tried first, and fails
        self.box.run(0.6)
        self.assertEqual(self.hw.midi, [(NOTE_ON, 36, 100, 1), (NOTE_OFF, 36, 0, 1)])

    def test_all_notes_off_goes_out_before_a_new_note_on_that_channel(self):
        self.unplug()
        for note in range(40):                     # more lost note offs than the box keeps
            self.engine.send_midi(NOTE_OFF, note, 0)
        self.plug_in()
        self.engine.send_midi(NOTE_ON, 60, 100)    # played before the box got round to recovering
        self.box.run(0.6)
        kinds = [(m[0], m[1]) for m in self.hw.midi]
        self.assertEqual(kinds[:3], [(CC, 120), (CC, 123), (NOTE_ON, 60)])
        self.assertEqual(kinds.count((CC, 123)), 1)
        self.assertEqual([m for m in self.hw.midi if m[0] == NOTE_OFF], [])    # all notes off covered them

    def test_two_lost_note_offs_for_one_note_are_both_sent(self):
        """Two pads can send the same note. Each press needs its own note off."""
        self.unplug()
        self.engine.send_midi(NOTE_OFF, 60, 0)
        self.engine.send_midi(NOTE_OFF, 60, 0)
        self.plug_in()
        self.box.run(0.6)
        self.assertEqual(self.hw.midi, [(NOTE_OFF, 60, 0, 1), (NOTE_OFF, 60, 0, 1)])

    def test_a_lost_note_off_survives_a_second_press_that_also_fails(self):
        """The note on of the second press never reached the synth, so the first note is still stuck there."""
        self.hw.press_pad(0)
        self.box.run(0.05)
        self.unplug()
        self.hw.release_pad(0)                     # note off lost
        self.box.run(0.05)
        self.hw.press_pad(0)                       # pressed again: this note on is lost too
        self.box.run(0.05)
        self.plug_in()
        self.box.run(0.6)
        self.assertEqual(self.hw.midi, [(NOTE_ON, 36, 100, 1), (NOTE_OFF, 36, 0, 1)])

    def test_more_lost_note_offs_than_the_box_keeps_end_in_all_notes_off(self):
        """The box keeps a limited number. Past that it lets every note on that channel go, and says so."""
        self.unplug()
        for note in range(40):
            self.engine.send_midi(NOTE_OFF, note, 0)
        self.plug_in()
        self.box.run(0.6)
        self.assertEqual(self.hw.midi, [(CC, 120, 0, 1), (CC, 123, 0, 1)])     # they cover the kept note offs too
        logs = [m["log"] for m in self.box.link.messages("log")]
        self.assertTrue(any("all notes off" in text for text in logs), logs)

    def test_it_keeps_trying_while_midi_is_still_down(self):
        self.hw.press_pad(0)
        self.box.run(0.05)
        self.unplug()
        self.hw.release_pad(0)
        self.box.run(2.0)                          # down for a long time
        self.plug_in()
        self.box.run(0.6)
        self.assertEqual(self.hw.midi[-1], (NOTE_OFF, 36, 0, 1))

    def test_a_lost_knob_message_does_not_cut_notes_that_are_held(self):
        self.hw.press_pad(0)                       # a note is held the whole time
        self.box.run(0.05)
        self.unplug()
        self.turn(0, 0.2)                          # only a knob message is lost
        self.plug_in()
        self.turn(0, 1.0)
        self.assertEqual([m for m in self.hw.midi if m[0] == NOTE_OFF], [])

    def test_a_knob_turned_while_midi_was_down_is_sent_when_it_comes_back(self):
        """The knob does not move again, but the synth must still end up where the knob is."""
        self.unplug()
        self.turn(0, 1.0)
        self.plug_in()
        self.box.run(0.1)
        self.assertEqual([m for m in self.hw.midi if m[0] == CC], [(CC, 74, 127, 1)])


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
