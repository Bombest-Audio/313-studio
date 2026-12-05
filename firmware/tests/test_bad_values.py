"""The app can send anything, so a bad value must be refused, not stop the engine (docs/live-link.md "App -> box").
Run from the repo root: python3 -m unittest discover -s firmware/tests -v"""
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from boxcase import BoxCase  # noqa: E402

LOGO = list(range(32))

# Refused: nothing changes and the box says why. (path, value)
BAD_SETS = [
    # the beat
    ("beat.swing", "abc"), ("beat.swing", None), ("beat.tempo", "fast"), ("beat.tempo", None), ("beat.tempo", True),
    ("beat.current", "two"), ("beat.current", 99), ("beat.current", -1), ("beat.current", 0.5),
    ("beat.patterns.x.kick", "x..."), ("beat.patterns.-1.kick", "x"), ("beat.patterns.999.kick", "x"),
    ("beat.patterns.0.kick", 5), ("beat.patterns.0.nope", "x"), ("beat.chain", "a"), ("beat.chain", [99]),
    # the path itself
    (5, 1), (["a"], 1), (None, 1), ("nope.x", 1), ("sounds.nope.pitch", 1), ("pads.99", "kick"), ("pads.-1", "kick"),
    # numbers that are not numbers, or out of range
    ("volume", "loud"), ("volume", 7), ("volume", None), ("volume", float("nan")), ("volume", float("inf")),
    ("sounds.kick.pitch", "high"), ("sounds.kick.pitch", True), ("sounds.kick.resonance", "bad"),
    ("sounds.kick.resonance", None), ("sounds.kick.resonance", 0), ("sounds.kick.resonance", 99), ("sounds.kick.decay_ms", None),
    ("sounds.kick.decay_ms", 0), ("sounds.kick.wave", "wobble"), ("sounds.kick.wave", ["x"]),
    ("sounds.kick.drop", 5), ("sounds.kick", 5), ("sounds", {}),
    ("fx.echo.mix", "wet"), ("fx.echo", 5), ("fx.crush", 2), ("fx", {}),
    ("midi.channel", "x"), ("midi.channel", 99), ("midi.pad_notes.3", 300), ("midi.pad_notes.3", "x"),
    ("midi.pad_notes", [1, 2]), ("midi.enabled", "yes"),
    # text and choices
    ("name", 5), ("demo_lock", "yes"), ("screen.play_view", 7), ("screen.play_view", "nope"), ("screen.boot_text", 5),
    ("screen.logo", [1, 2]), ("screen.logo", "x"), ("screen.logo", [-1] * 32), ("moves.when", "sometimes"),
    ("moves.shake", 5), ("hand.swipe_up", ["a"]), ("hand.colour", None),
    # mappings
    ("knobs", {}), ("knobs.tone", 5), ("knobs.tone", {"target": 5, "min": 0, "max": 1}),
    ("knobs.tone", {"target": "volume", "min": None, "max": 1}), ("knobs.tone.min", "x"),
    ("moves.tilt_x", "x"), ("moves.tilt_x", {"target": "none", "min": "a", "max": 1}),
    ("hand.distance", [1]), ("hand.distance.max", None),
    # pads
    ("pads", 3), ("pads.3", 7), ("pads.3", "nope"), ("pads.3", ["a"]),
]

# Accepted, and applied. These are what the app really sends.
GOOD_SETS = [
    ("volume", 0.4), ("name", "My beat"), ("sounds.kick.decay_ms", 300), ("sounds.kick.pitch", 90.5),
    ("sounds.kick.resonance", 1.2), ("sounds.kick.wave", "square"), ("sounds.kick.wave", "clip"), ("sounds.kick.clip", "clap2.wav"), ("fx.echo.mix", 0.5), ("fx.crush", 0.25), ("fx.drive", 1),
    ("beat.tempo", 90), ("beat.swing", 0.3), ("beat.current", 0), ("beat.patterns.1.kick", "x...x...x...x..."),
    ("beat.chain", [0]), ("pads.3", None), ("pads.3", "snare"), ("midi.enabled", True), ("midi.channel", 5),
    ("midi.pad_notes.3", 60), ("midi.knob_cc.1", 20), ("moves.when", "always"), ("moves.shake", "randomize"),
    ("hand.swipe_up", "tempo_up"), ("hand.colour", "pick_kit"), ("screen.boot_text", "HELLO"),
    ("screen.play_view", "bpm"), ("screen.logo", LOGO), ("screen.logo", None),
    ("knobs.tone", {"target": "selected.pitch", "min": 100, "max": 900}), ("knobs.tone.max", 5000),
    ("moves.tilt_x", {"target": "selected.pitch", "min": -12, "max": 12}),
    ("hand.distance", {"target": "fx.echo.mix", "min": 0, "max": 1}),
]

# Commands with the wrong kind of field. Nothing changes and the engine keeps going.
BAD_COMMANDS = [
    {"cmd": "pad", "n": "x", "sound": "kick"}, {"cmd": "pad", "n": None}, {"cmd": "pad", "n": 1, "sound": ["a"]},
    {"cmd": "pad", "n": 1.5, "sound": "kick"}, {"cmd": "pad", "n": True, "sound": "kick"},
    {"cmd": "pad", "n": 99, "sound": "kick"}, {"cmd": "pad", "n": 1, "sound": "nope"}, {"cmd": "pad"},
    {"cmd": "play", "sound": ["a"]}, {"cmd": "play", "sound": 5}, {"cmd": "play", "sound": {"a": 1}},
    {"cmd": "record", "name": 5}, {"cmd": "record", "name": "../bad"}, {"cmd": "beat", "action": ["x"]},
    {"cmd": ["odd"]}, {"cmd": {"a": 1}}, {"cmd": "nope"}, {}, {"set": None}, {"set": ["a"], "v": 1},
]


class Survives(BoxCase):
    def plays(self):
        """Press a few pads, start the beat and run. Raises if the engine stops."""
        seen = len(self.box.link.messages("ev"))
        for n in range(4):
            self.pad(n)
        self.key("PLAY")
        self.box.run(0.6)
        self.key("PLAY")
        self.assertGreater(len(self.box.link.messages("ev")), seen)


class BadSets(Survives):
    def test_every_bad_set_is_refused_and_changes_nothing(self):
        for path, value in BAD_SETS:
            with self.subTest(path=path, value=value):
                before = self.engine.snapshot()
                acks = len(self.box.link.messages("ack"))
                self.box.send(set=path, v=value)
                new = self.box.link.messages("ack")[acks:]
                self.assertEqual(len(new), 1)
                self.assertFalse(new[0]["ok"])
                self.assertTrue(new[0]["error"])
                self.assertEqual(self.engine.snapshot(), before)
        self.plays()

    def test_the_error_says_what_to_do(self):
        def refused(path, value):
            self.box.send(set=path, v=value)
            return self.box.link.messages("ack")[-1]["error"]
        self.assertIn("number", refused("sounds.kick.pitch", "high"))
        self.assertIn("allowed 5 to 5000", refused("sounds.kick.decay_ms", 0))
        self.assertIn("grid", refused("screen.play_view", "nope"))
        self.assertNotIn("using", refused("screen.play_view", "nope"))       # the file loader says it falls back; a refusal does not
        self.assertIn("no such setting", refused("nope.x", 1))

    def test_every_good_set_is_applied(self):
        for path, value in GOOD_SETS:
            with self.subTest(path=path, value=value):
                self.box.send(set=path, v=value)
                ack = self.box.link.messages("ack")[-1]
                self.assertTrue(ack["ok"], ack)
                self.assertIsNone(ack["error"])
        self.plays()

    def test_a_good_set_lands_in_the_project(self):
        self.box.send(set="sounds.kick.decay_ms", v=300)
        self.assertEqual(self.engine.project["sounds"]["kick"]["decay_ms"], 300)
        self.box.send(set="pads.3", v="snare")
        self.assertEqual(self.engine.project["pads"][3], "snare")
        self.box.send(set="knobs.tone", v={"target": "selected.pitch", "min": 100, "max": 900})
        self.assertEqual(self.engine.project["knobs"]["tone"]["max"], 900)

    def test_a_value_is_stored_the_way_the_file_loader_would(self):
        self.box.send(set="midi.channel", v=5.0)
        self.assertEqual(self.engine.project["midi"]["channel"], 5)
        self.assertIsInstance(self.engine.project["midi"]["channel"], int)
        self.box.send(set="fx.echo", v={"mix": 0.2})                      # the rest of the echo keeps working
        self.assertEqual(self.engine.project["fx"]["echo"]["mix"], 0.2)
        self.assertIn("time_ms", self.engine.project["fx"]["echo"])
        self.box.send(set="moves.when", v="shift")                          # an older project's word for "live"
        self.assertEqual(self.engine.project["moves"]["when"], "live")
        self.plays()

    def test_a_bad_set_does_not_reach_the_hardware(self):
        before = self.hw.volume
        self.box.send(set="volume", v="loud")
        self.assertEqual(self.hw.volume, before)

    def test_demo_lock_only_takes_true_or_false(self):
        self.box.send(set="demo_lock", v="yes")
        self.assertFalse(self.engine.controls.locked)
        self.box.send(set="demo_lock", v=True)
        self.assertTrue(self.engine.controls.locked)


class Resonance(Survives):
    """The filter's Q goes straight to synthio when a sound with a tone plays, so it has to be a real number."""

    def test_a_refused_resonance_cannot_break_playing_a_filtered_sound(self):
        self.box.send(set="sounds.kick.tone_hz", v=2000)
        self.box.send(set="sounds.kick.resonance", v="bad")
        self.assertFalse(self.box.link.messages("ack")[-1]["ok"])
        self.assertEqual(self.engine.project["sounds"]["kick"]["resonance"], 0.7)
        self.engine.play_sound("kick")
        self.plays()

    def test_a_project_file_with_an_out_of_range_resonance_is_clamped(self):
        from box import project as P
        project, errors = P.load('{"sounds": {"kick": {"resonance": 99, "tone_hz": 2000}}, "pads": ["kick"]}')
        self.assertTrue(any("resonance" in e for e in errors))
        self.assertEqual(project["sounds"]["kick"]["resonance"], 2.0)    # a synth wave stops at 2 (it clips above)
        project, errors = P.load('{"sounds": {"hat": {"wave": "noise", "resonance": 99}}, "pads": ["hat"]}')
        self.assertEqual(project["sounds"]["hat"]["resonance"], 10)     # noise keeps the wider range


class BadCommands(Survives):
    def test_every_bad_command_is_ignored(self):
        for command in BAD_COMMANDS:
            with self.subTest(command=command):
                before = self.engine.snapshot()
                self.box.send(**command)
                self.assertEqual(self.engine.snapshot(), before)
        self.plays()

    def test_a_bad_pad_command_says_so_in_the_log(self):
        self.box.send(cmd="pad", n="x", sound="kick")
        logs = [m["log"] for m in self.box.link.messages("log")]
        self.assertTrue(any("pad" in text for text in logs), logs)

    def test_a_good_pad_command_still_works(self):
        self.box.send(cmd="pad", n=2, sound="clap")
        self.assertEqual(self.engine.project["pads"][2], "clap")
        self.box.send(cmd="pad", n=2, sound=None)
        self.assertIsNone(self.engine.project["pads"][2])

    def test_a_command_that_fails_inside_is_logged_and_the_loop_goes_on(self):
        def explode(sound):
            raise RuntimeError("the hardware said no")
        self.engine.play_sound = explode
        self.box.send(cmd="play", sound="kick")
        logs = [m["log"] for m in self.box.link.messages("log")]
        self.assertTrue(any("the hardware said no" in text for text in logs), logs)
        del self.engine.play_sound
        self.plays()

    def test_a_set_that_fails_inside_still_gets_its_ack(self):
        def explode(path, value):
            raise RuntimeError("the hardware said no")
        self.engine.settings.set = explode
        self.box.send(set="volume", v=0.5)
        ack = self.box.link.messages("ack")[-1]
        self.assertFalse(ack["ok"])
        self.assertIn("the hardware said no", ack["error"])


class BadPadAssignments(Survives):
    """box.pads.assign(n, name) from team code uses the same door."""

    def test_assign_pad_refuses_what_is_not_a_pad_or_a_sound(self):
        before = list(self.engine.project["pads"])
        for n, name in ((99, "kick"), (-1, "kick"), ("x", "kick"), (1.5, "kick"), (True, "kick"), (1, "nope"), (1, ["a"]),
                        (1, 5)):
            with self.subTest(n=n, name=name):
                self.assertFalse(self.engine.assign_pad(n, name))
        self.assertEqual(self.engine.project["pads"], before)

    def test_assign_pad_takes_a_sound_or_none(self):
        self.assertTrue(self.engine.assign_pad(4, "clap"))
        self.assertEqual(self.engine.project["pads"][4], "clap")
        self.assertTrue(self.engine.assign_pad(4, None))
        self.assertIsNone(self.engine.project["pads"][4])


if __name__ == "__main__":
    unittest.main()
