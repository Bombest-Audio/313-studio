"""Recording from the box's own mic: what goes in the file, and what the box does around it. No mic is needed: the
pretend one hands over samples like the real one's, hiss included.
Run from the repo root: python3 -m unittest discover -s firmware/tests -v"""
import math
import os
import random
import struct
import sys
import unittest
import wave
from array import array
from types import SimpleNamespace
from unittest.mock import Mock, patch

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from boxcase import BoxCase  # noqa: E402
from test_play_clip import real_hw  # noqa: E402
from box import hooks, mic  # noqa: E402

MIDDLE = 32751          # where the box's filter puts silence
HISS = 18               # its own noise, worked out from CircuitPython's filter: loud enough to matter


def heard(seconds=mic.SECONDS, tone=0, at=0.0, length=None, hz=440):
    """What the mic hands over: hiss, with a tone of this peak from `at` for `length` seconds."""
    noise = random.Random(313)
    first = int(at * mic.RATE)
    last = first + int((seconds if length is None else length) * mic.RATE)
    samples = []
    for i in range(int(seconds * mic.RATE)):
        sound = tone * math.sin(2 * math.pi * hz * i / mic.RATE) if first <= i < last else 0
        samples.append(MIDDLE + int(noise.gauss(0, HISS) + sound))
    return samples


def signed(clip):
    return array("h", bytes(clip))


class ClipTest(unittest.TestCase):
    def clip(self, samples):
        clip = mic.to_clip(array("H", samples))
        return None if clip is None else signed(clip)

    def test_file_names_are_safe(self):
        self.assertEqual(mic.clean_name("my_clap_2"), "my_clap_2")
        for bad in ("", "../x", "a b", "Big", "x" * 30, None, 5):
            self.assertIsNone(mic.clean_name(bad), repr(bad))

    def test_project_recording_identifiers_include_app_generated_names(self):
        for name in ("mic_" + "a" * 32, "Imported-Clip_1"):
            self.assertEqual(mic.clean_clip_name(name), name)
        self.assertIsNone(mic.clean_clip_name("../escape"))

    def test_wav_header_is_44_bytes_and_says_how_long(self):
        head = mic.wav_header(100)
        self.assertEqual(len(head), 44)
        self.assertEqual(struct.unpack("<I", head[40:44])[0], 200)

    def test_the_rate_is_the_one_the_mixer_plays(self):
        from box import audiobudget
        self.assertEqual(mic.RATE, audiobudget.RATE)
        self.assertEqual(struct.unpack("<I", mic.wav_header(1)[24:28])[0], audiobudget.RATE)

    def test_a_loud_sound_is_centred_and_levelled(self):
        clip = self.clip(heard(tone=8000))
        self.assertAlmostEqual(max(max(clip), -min(clip)), mic.PEAK, delta=200)
        self.assertLess(abs(sum(clip) / len(clip)), 100)

    def test_a_sound_as_loud_as_the_mic_goes_does_not_wrap_round(self):
        clip = self.clip([0 if i // 50 % 2 else 65535 for i in range(4000)])
        self.assertLessEqual(max(clip), 32767 * 0.91)
        self.assertGreaterEqual(min(clip), -32768 * 0.91)

    def test_hiss_alone_is_no_sound(self):
        self.assertIsNone(self.clip(heard()))
        self.assertIsNone(self.clip([MIDDLE] * mic.SAMPLES))
        self.assertIsNone(self.clip([0] * mic.SAMPLES))         # no mic in the socket: the pin never moves
        self.assertIsNone(self.clip([]))

    def test_a_voice_at_arms_length_is_heard(self):
        """65 dB, ordinary talking, is a peak of about 250 from this mic."""
        clip = self.clip(heard(tone=250, at=0.5, length=0.8))
        self.assertGreater(max(clip), 16000 // 2)

    def test_a_quiet_take_is_not_turned_into_a_roar(self):
        clip = self.clip(heard(tone=130, at=0.5, length=0.5))
        self.assertLess(max(clip), 0.45 * 32767)

    def test_the_quiet_before_a_clap_is_cut_so_it_lands_on_the_beat(self):
        clip = self.clip(heard(tone=9000, at=0.7, length=0.1))
        first = next(i for i, s in enumerate(clip) if abs(s) > 6000)
        self.assertLess(first / mic.RATE, 0.013)                # two blocks at most
        self.assertLess(len(clip) / mic.RATE, 0.2)              # and the quiet after it is gone too

    def test_the_volume_goes_into_the_clip(self):
        clip = signed(mic.to_clip(array("H", heard(tone=8000)), 0.5))
        self.assertAlmostEqual(max(clip), mic.PEAK / 2, delta=200)

    def test_the_end_fades_out(self):
        clip = self.clip(heard(tone=9000))                      # still sounding when the two seconds are up
        self.assertEqual(clip[-1], 0)
        self.assertLess(max(abs(s) for s in clip[-12:]), 0.1 * 32767)


class StallingMic:
    """PDMIn.record() as the box has it: it can stop early, and says how far it got."""

    def __init__(self, *stops):
        self.stops = list(stops)
        self.closed = False
        self.given = 0

    def record(self, into, length):
        n = min(length, self.stops.pop(0)) if self.stops else length
        for i in range(n):
            into[i] = (self.given + i) % 65536
        self.given += n
        return n

    def deinit(self):
        self.closed = True


class RecordTest(unittest.TestCase):
    def setUp(self):
        self.record = real_hw().record_samples
        self.log = []
        self.out = Mock(playing=True)
        self.box = SimpleNamespace(out=self.out, log=self.log.append)

    def take(self, pdm):
        make = pdm if isinstance(pdm, Mock) else Mock(return_value=pdm)
        module = self.record.__globals__
        with patch.dict(module, audiobusio=SimpleNamespace(PDMIn=make)):
            return self.record(self.box)

    def test_two_seconds_with_the_first_moment_thrown_away(self):
        pdm = StallingMic()
        take = self.take(pdm)
        self.assertEqual(len(take), 2 * 22050)
        self.assertEqual(take[0], mic.SETTLE)
        self.assertTrue(pdm.closed)
        self.assertEqual(self.log, [])

    def test_the_speaker_is_paused_while_it_records(self):
        order = []
        self.out.pause.side_effect = lambda: order.append("pause")
        self.out.resume.side_effect = lambda: order.append("resume")
        pdm = StallingMic()
        real = pdm.record
        pdm.record = lambda *a: (order.append("record"), real(*a))[1]
        self.take(pdm)
        self.assertEqual((order[0], order[-1]), ("pause", "resume"))
        self.assertIn("record", order)

    def test_a_take_that_is_held_up_carries_on(self):
        take = self.take(StallingMic(mic.SETTLE, 500, 700))
        self.assertEqual(len(take), mic.SAMPLES)
        self.assertEqual([take[i] - mic.SETTLE for i in (0, 499, 500, 1199, 1200)], [0, 499, 500, 1199, 1200])
        self.assertIn("held up 2 times", self.log[0])

    def test_a_mic_that_never_gets_going_does_not_hang_the_box(self):
        take = self.take(StallingMic(*[0] * 1000))
        self.assertEqual(len(take), 0)
        self.out.resume.assert_called_once()

    def test_no_mic_or_no_memory_is_logged_and_the_sound_comes_back(self):
        for error in (ValueError("pin in use"), RuntimeError("no state machine"), MemoryError()):
            with self.subTest(error=repr(error)):
                self.out.resume.reset_mock()
                self.assertIsNone(self.take(Mock(side_effect=error)))
                self.out.resume.assert_called_once()
                self.assertIn("microphone unavailable", self.log[-1])

    def test_the_sound_comes_back_when_the_mic_will_not_close(self):
        pdm = StallingMic()
        pdm.deinit = Mock(side_effect=RuntimeError("busy"))
        with self.assertRaises(RuntimeError):
            self.take(pdm)
        self.out.resume.assert_called_once()

    def test_a_box_with_no_sound_card_still_records(self):
        self.box.out = None
        self.assertEqual(len(self.take(StallingMic())), mic.SAMPLES)

    def test_a_box_short_of_memory_records_one_second(self):
        class Tight(array):
            def __mul__(self, n):
                if n > mic.RATE:
                    raise MemoryError
                return array.__mul__(self, n)
        with patch.object(mic, "array", Tight):
            self.assertEqual(len(self.take(StallingMic())), mic.RATE)
        self.assertIn("1.0 seconds", self.log[-1])


class BoxTest(BoxCase):
    def record(self, name="clap2", samples=None):
        self.hw.mic_samples = heard(tone=6000, at=0.4, length=0.3) if samples is None else samples
        self.box.send(cmd="record", name=name)
        return self.box.link.messages("recorded")[-1]

    def test_a_recording_is_a_wav_the_mixer_can_play(self):
        self.assertEqual(self.record(), {"recorded": "clap2", "ok": True, "error": None})
        with wave.open(os.path.join(self.box.root, "sounds", "clap2.wav")) as w:
            self.assertEqual((w.getframerate(), w.getnchannels(), w.getsampwidth()), (22050, 1, 2))
            self.assertAlmostEqual(w.getnframes() / 22050, 0.35, delta=0.05)

    def test_recording_and_erasing_mark_the_box_copy_as_authoritative(self):
        self.record()
        path = os.path.join(self.box.root, "sounds", "clap2.wav")
        self.assertTrue(os.path.exists(path + ".box"))
        mic.erase_clip(self.box.root, "clap2")
        self.assertFalse(os.path.exists(path))
        self.assertTrue(os.path.exists(path + ".box"))

    def test_a_silent_mic_is_reported(self):
        self.assertFalse(self.record("quiet", heard())["ok"])
        self.assertFalse(os.path.exists(os.path.join(self.box.root, "sounds", "quiet.wav")))

    def test_a_box_with_no_mic_is_reported(self):
        self.box.send(cmd="record", name="none")
        self.assertFalse(self.box.link.messages("recorded")[-1]["ok"])

    def test_a_bad_name_is_refused(self):
        self.assertFalse(self.record("../evil")["ok"])
        self.assertFalse(os.path.exists(os.path.join(self.box.root, "..", "evil.wav")))

    def test_the_recordings_are_let_go_before_one_is_written_over(self):
        self.record()
        self.assertEqual(self.hw.clips_stopped, 1)

    def test_a_full_disk_leaves_no_half_a_file(self):
        with patch.object(mic, "wav_header", side_effect=OSError(28, "No space left on device")):
            self.assertFalse(self.record("full")["ok"])
        self.assertEqual([f for f in os.listdir(os.path.join(self.box.root, "sounds")) if f.startswith("full")], [])

    def test_a_full_disk_keeps_the_recording_that_was_there(self):
        path = os.path.join(self.box.root, "sounds", "clap2.wav")
        self.record()
        with open(path, "rb") as f:
            before = f.read()
        with patch.object(mic, "wav_header", side_effect=OSError(28, "No space left on device")):
            self.assertFalse(self.record()["ok"])
        with open(path, "rb") as f:
            self.assertEqual(f.read(), before)

    def test_failed_install_preserves_the_previous_recording(self):
        path = os.path.join(self.box.root, "sounds", "clap2.wav")
        self.record()
        with open(path, "rb") as f:
            before = f.read()
        rename = os.rename

        def refuse_install(source, target):
            if source.endswith(".tmp"):
                raise OSError(5, "cannot install take")
            rename(source, target)

        with patch.object(mic.os, "rename", side_effect=refuse_install):
            self.assertFalse(self.record()["ok"])
        with open(path, "rb") as f:
            self.assertEqual(f.read(), before)
        self.assertFalse(os.path.exists(path + ".tmp"))
        self.assertFalse(os.path.exists(path + ".bak"))

    def test_interrupted_replacement_is_recovered(self):
        path = os.path.join(self.box.root, "sounds", "clap2.wav")
        self.record()
        before = self.box.read_disk("sounds/clap2.wav")
        os.rename(path, path + ".bak")
        mic.recover_clips(self.box.root)
        self.assertEqual(self.box.read_disk("sounds/clap2.wav"), before)
        self.assertFalse(os.path.exists(path + ".bak"))

    def test_processing_out_of_memory_returns_a_recording_reply(self):
        with patch.object(mic, "to_clip", side_effect=MemoryError("no heap")):
            result = self.record()
        self.assertFalse(result["ok"])
        self.assertIn("could not record", result["error"])
        self.assertFalse(self.engine._mic)

    def test_a_second_recording_replaces_the_first(self):
        path = os.path.join(self.box.root, "sounds", "clap2.wav")
        self.record()
        first = os.path.getsize(path)
        self.assertTrue(self.record(samples=heard(tone=6000, at=0.2, length=1.0))["ok"])
        self.assertGreater(os.path.getsize(path), first)
        self.assertEqual([f for f in os.listdir(os.path.dirname(path)) if f.endswith(".tmp")], [])

    def test_a_recorded_clip_plays_through_the_clip_path(self):
        self.record()
        self.box.send(**{"set": "sounds.kick.wave", "v": "clip"})
        self.box.send(**{"set": "sounds.kick.clip", "v": "clap2.wav"})
        self.box.send(cmd="play", sound="kick")
        self.assertTrue(self.hw.clips[-1].endswith("/sounds/clap2.wav"))


RECORDER = """import box

@box.on_pad
def hit(n):
    slot = box.sounds["slot1"]
    if n == 1:
        box.screen.text("YES" if slot.record() else "NO", 5)
    if n == 2:
        slot.erase()
    if n == 3:
        box.screen.text(str(slot.recorded), 5)
    if n == 4:
        slot.stop()
    if n == 5:
        box.sounds["kick"].record()
    if n == 6:
        slot.recorded = True

@box.every(0.5)
def tick():
    box.beat.tempo += 1
"""


class TeamCodeTest(BoxCase):
    """box.sounds["slot1"].record(), .erase(), .recorded and .stop(), with no app connected."""
    MY_BOX = RECORDER

    def setUp(self):
        super().setUp()
        kick = self.engine.project["sounds"]["kick"]
        self.engine.project["sounds"]["slot1"] = dict(kick, wave="clip", clip="slot1.wav", volume=0.6)
        self.engine.project["pads"][0] = "slot1"
        self.file = os.path.join(self.box.root, "sounds", "slot1.wav")
        self.hw.mic_samples = heard(tone=6000, at=0.4, length=0.3)
        real = self.hw.record_samples

        def takes_two_seconds():
            self.box.now += 2.2
            return real()
        self.hw.record_samples = takes_two_seconds

    def said(self):
        return self.engine.toasts.current(self.box.now_ms())[0]

    def test_it_records_at_the_sounds_volume_and_plays(self):
        self.pad(1)
        loudest = max(signed(self.box.read_disk("sounds/slot1.wav")[44:]))
        self.assertAlmostEqual(loudest, 0.6 * mic.PEAK, delta=300)          # the sound's volume is in the file
        self.pad(0)
        self.assertEqual(self.hw.clips, [self.file.replace(os.sep, "/")])
        self.pad(3)
        self.assertEqual(self.said(), "True")
        self.assertEqual(self.box.link.messages("err"), [])

    def test_a_silent_take_keeps_the_old_recording(self):
        self.pad(1)
        before = self.box.read_disk("sounds/slot1.wav")
        self.hw.mic_samples = heard()
        self.pad(1)
        self.assertEqual(self.said(), "NO SOUND")
        self.assertEqual(self.box.read_disk("sounds/slot1.wav"), before)

    def test_erase_empties_it_and_an_empty_one_can_be_erased_again(self):
        self.pad(1)
        self.pad(2)
        self.pad(2)
        self.assertFalse(os.path.exists(self.file))
        self.pad(3)
        self.assertEqual(self.said(), "False")
        self.assertEqual(self.box.link.messages("err"), [])

    def test_an_erase_the_disk_refuses_says_so(self):
        self.pad(1)
        with patch.object(os, "remove", side_effect=OSError(30, "Read-only file system")):
            self.pad(2)
        self.assertEqual(self.said(), "NO SAVE")
        self.assertIn("could not erase", str(self.box.link.messages("log")))
        self.assertTrue(os.path.exists(self.file))
        self.assertEqual(self.box.link.messages("err"), [])

    def test_the_rest_of_the_pass_uses_the_time_after_a_pad_recorded(self):
        seen = []
        real = hooks.run_timers
        with patch.object(hooks, "run_timers", lambda now, *more: seen.append(now) or real(now, *more)):
            self.hw.press_pad(1)
            self.box.run(0.01)
        self.assertEqual(seen, [self.box.now_ms()])

    def test_stop_stops_a_recording(self):
        self.pad(4)
        self.assertEqual(self.hw.clips_cut, [self.engine.root + "/sounds/slot1.wav"])

    def test_a_sound_that_is_not_a_recording_says_so(self):
        self.pad(5)
        self.assertIn("kick is not a recording", self.box.link.messages("err")[-1]["err"]["text"])

    def test_recorded_cannot_be_set(self):
        self.pad(6)
        self.assertIn(".record()", self.box.link.messages("err")[-1]["err"]["text"])

    def test_timers_carry_on_after_the_two_seconds_and_do_not_burst(self):
        tempo = self.engine.beat.tempo
        self.hw.press_pad(1)
        self.box.run(0.01)
        self.assertEqual(self.engine._now, self.box.now_ms())
        self.assertLessEqual(self.engine.beat.tempo - tempo, 1)
        self.box.run(1.0)
        self.assertLessEqual(self.engine.beat.tempo - tempo, 3)

    def test_a_clip_name_that_leaves_the_sounds_folder_is_refused(self):
        self.engine.project["sounds"]["slot1"]["clip"] = "../evil.wav"
        self.pad(1)
        self.assertIn("is not a recording", self.box.link.messages("err")[-1]["err"]["text"])


class TimerRecordsTest(BoxCase):
    """A recording takes longer than the timer that makes it."""
    MY_BOX = ("import box\n\n\n@box.every(1)\ndef again():\n    if 'slot1' in box.sounds:\n"
              "        box.sounds['slot1'].record()\n")

    def test_a_timer_waits_its_time_after_a_long_recording(self):
        kick = self.engine.project["sounds"]["kick"]
        self.engine.project["sounds"]["slot1"] = dict(kick, wave="clip", clip="slot1.wav")
        self.hw.mic_samples = heard(tone=6000, at=0.4, length=0.3)
        real, began, passes = self.hw.record_samples, [], []

        def takes_two_seconds():
            began.append(self.box.now)
            self.box.now += 2.2
            return real()
        self.hw.record_samples = takes_two_seconds
        cuts = self.engine._release_cuts
        self.engine._release_cuts = lambda now: passes.append((now, self.box.now_ms())) or cuts(now)
        for _ in range(1000):
            if len(began) < 3:
                self.box.run(0.01)
        self.assertEqual(self.box.link.messages("err"), [])
        self.assertGreaterEqual(began[2] - began[1], 2.2 + 0.95)        # 2.2 s recording, then the timer's second
        self.assertEqual([now for now, _ in passes], [real_now for _, real_now in passes])


if __name__ == "__main__":
    unittest.main()
