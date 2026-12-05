"""The three starters (drum machine, melodic synth, effects processor) and the same-clicks contract every lesson counts
on: docs/superpowers/specs/2026-11-25-three-boxes-design.md. Also the fallback starters, on an engine without
box.effects and the all.* knob targets.
Run from the repo root: python3 -m unittest discover -s firmware/tests -v"""
import hashlib
import json
import os
import sys
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from boxcase import ROOT  # noqa: E402
from sim import simbox  # noqa: E402,F401  (puts the engine's lib folder on the path)
from sim.simbox import SimBox  # noqa: E402
import box  # noqa: E402
from box import api, hooks, mapping  # noqa: E402
from box import project as projectmod  # noqa: E402

sys.path.insert(0, os.path.join(ROOT, "tools"))
import starter_levels  # noqa: E402

CIRCUITPY = os.path.join(ROOT, "CIRCUITPY")
EXAMPLES = os.path.join(ROOT, "examples")
FALLBACK = os.path.join(EXAMPLES, "fallback")
DRUM = (os.path.join(CIRCUITPY, "project.json"), os.path.join(CIRCUITPY, "my_box.py"))


def pair(folder, name):
    return os.path.join(folder, name + "_project.json"), os.path.join(folder, name + ".py")


STARTERS = {
    "beat_machine": DRUM,
    "melodic_synth": pair(EXAMPLES, "melodic_synth"),
    "effects_box": pair(EXAMPLES, "effects_box"),
    "rhythm_game": pair(EXAMPLES, "rhythm_game"),
}
FALLBACKS = {
    "melodic_synth": pair(FALLBACK, "melodic_synth"),
    "effects_box": pair(FALLBACK, "effects_box"),
}
DRUM_SHA256 = {
    "project.json": "318e2b8725af3b9c1bea26968ae2c3b5af08ad817bb7349c2b8442b75c0601ac",
    "my_box.py": "184002a0a4ab6fa374be0e94d48014f1a7c0a7972337964274ee2903b974312d",
}
MISSION_4_JOB = {"beat_machine": "selected.pitch", "melodic_synth": "selected.pitch", "effects_box": "fx.echo.feedback",
                 "rhythm_game": "selected.pitch"}
SCALE_HZ = [110, 130.81, 146.83, 164.81, 196, 220, 261.63, 293.66, 329.63, 392, 440, 523.25, 587.33, 659.26, 783.99, 880]
HOOK_LINES = 8                         # import box, two blank lines, and the pad 16 hook


def read(path):
    with open(path) as f:
        return f.read()


def boot(paths):
    b = SimBox(project_text=read(paths[0]), my_box_text=read(paths[1]))
    b.run(1.7)
    return b


def tap(b, n):
    b.hw.press_pad(n)
    b.run(0.03)
    b.hw.release_pad(n)
    b.run(0.03)


def key(b, name):
    b.hw.press_key(name)
    b.run(0.03)
    b.hw.release_key(name)
    b.run(0.03)


def shown(b):
    cur = b.engine.toasts.current(b.now_ms())
    return cur[0] if cur else ""


def problems(b):
    return hooks.errors + b.link.messages("err") + b.link.messages("log")


class OldEngine:
    """Today's firmware (0.1.0): no box.effects, no all.* targets, no .wave and no knob numbers."""

    def __enter__(self):
        self.patches = [mock.patch.object(mapping, "ALL_PARAMS", ()), mock.patch.object(box, "VERSION", "0.1.0")]
        for p in self.patches:
            p.start()
        self.gone = [(box, "effects", box.effects), (api.Sound, "wave", api.Sound.wave)]
        self.gone += [(api.Knobs, name, getattr(api.Knobs, name)) for name in ("one", "two", "three")]
        for owner, name, _ in self.gone:
            delattr(owner, name)
        return self

    def __exit__(self, *exc):
        for owner, name, value in self.gone:
            setattr(owner, name, value)
        for p in self.patches:
            p.stop()


class DrumStarterTest(unittest.TestCase):
    def test_the_drum_starter_is_byte_for_byte_the_one_the_lessons_were_written_for(self):
        for path in DRUM:
            with open(path, "rb") as f:
                self.assertEqual(hashlib.sha256(f.read()).hexdigest(), DRUM_SHA256[os.path.basename(path)], path)


class SameClicks:
    """The contract, checked once for each starter below. The fallback starters keep it too, so the lessons work with
    them. The numbers in the test names are the design's."""
    NAME = PATHS = None                    # set by the classes below
    OLD = False                            # run on an engine without the new parts
    MAX_CODE_LINES = 65
    BEAT_HITS = 100                        # the least the beat plays in the half minute below

    def setUp(self):
        if self.OLD:
            engine = OldEngine()
            engine.__enter__()
            self.addCleanup(engine.__exit__)
        self.p, errors = projectmod.load(read(self.PATHS[0]))
        self.assertEqual(errors, [])
        self.code = read(self.PATHS[1])

    def boot(self):
        b = boot(self.PATHS)
        self.addCleanup(b.close)
        return b

    def test_the_id(self):
        self.assertEqual(self.p["personality"], self.NAME)

    def test_1_every_pad_holds_a_sound_and_pads_1_to_8_are_eight_different_synth_sounds(self):
        self.assertEqual(sum(1 for s in self.p["pads"] if s), 16)
        rows = [self.p["sounds"][s] for s in self.p["pads"][:8]]
        self.assertEqual(len(set(self.p["pads"][:8])), 8)
        self.assertEqual(len(set(json.dumps(s, sort_keys=True) for s in rows)), 8)
        for s in rows:
            self.assertNotEqual(s["wave"], "clip")
            self.assertGreater(s["volume"], 0)

    def test_2_the_first_sound_is_pad_1s(self):
        self.assertEqual(list(self.p["sounds"])[0], self.p["pads"][0])

    def test_3_one_pattern_of_10_to_14_steps_on_the_beat_pages_rows(self):
        self.assertEqual(len(self.p["beat"]["patterns"]), 1)
        pattern = self.p["beat"]["patterns"][0]
        self.assertLessEqual(set(pattern), set(self.p["pads"][:8]))
        self.assertIn(sum(row.count("x") for row in pattern.values()), range(10, 15))

    def test_4_the_boot_text(self):
        self.assertEqual(self.p["screen"]["boot_text"], "313 READY")

    def test_5_the_same_first_lines_on_the_same_line_numbers(self):
        drum, lines = read(DRUM[1]).split("\n"), self.code.split("\n")
        at = drum.index("import box")
        self.assertTrue(all(line.startswith("#") for line in lines[:at]))
        self.assertEqual(lines[at:at + HOOK_LINES], drum[at:at + HOOK_LINES])
        self.assertEqual(lines[at + HOOK_LINES - 1].strip(), "box.beat.next_pattern()")

    def test_5_pad_16_shows_drop_and_moves_to_the_next_pattern_and_nothing_else_shows_text(self):
        b = self.boot()
        words = []
        b.engine.screen_text = lambda text, seconds: words.append(text)
        with mock.patch.object(type(b.engine.beat), "next_pattern") as next_pattern:     # the class: Beat has slots
            tap(b, 15)
        self.assertEqual(words, ["DROP!"])
        self.assertEqual(next_pattern.call_count, 1)

    def test_5_every_other_job_is_its_own_hook(self):
        head, rest = self.code.split("box.beat.next_pattern()\n", 1)
        self.assertEqual(head.count("def "), 1)
        self.assertNotIn("n == 15", rest)
        for hook in rest.split("@box.")[1:]:
            self.assertLessEqual(hook.count("if n "), 1)

    def test_6_pad_12_can_be_replaced(self):
        raw = json.loads(read(self.PATHS[0]))
        del raw["sounds"][raw["pads"][11]]
        raw["sounds"]["team_take"] = {"wave": "clip", "clip": "team_take.wav"}
        raw["pads"][11] = "team_take"
        b = SimBox(project_text=json.dumps(raw), my_box_text=self.code)
        self.addCleanup(b.close)
        b.run(1.7)
        for n in (11, 12, 13, 14, 15):
            tap(b, n)
        self.assertTrue(b.hw.clips and b.hw.clips[0].endswith("/sounds/team_take.wav"))
        self.assertEqual(problems(b), [])

    def test_7_the_knobs(self):
        k = self.p["knobs"]
        self.assertEqual(k["fx"]["target"], "fx.echo.mix")
        self.assertNotIn("pitch", k["decay"]["target"])
        self.assertNotEqual(k["decay"]["target"], MISSION_4_JOB[self.NAME])
        for spec in list(k.values()) + [{"target": MISSION_4_JOB[self.NAME]}]:
            self.assertIsNotNone(mapping.resolve(spec["target"], "kick"), spec)

    def test_8_nothing_uses_the_motion_hand_or_mic_parts(self):
        for spec in (self.p["moves"]["tilt_x"], self.p["moves"]["tilt_y"], self.p["hand"]["distance"]):
            self.assertEqual(spec["target"], "none")
        for part in ("box.motion", "box.hand", "box.addons", "on_shake", "on_swipe", "on_tap"):
            self.assertNotIn(part, self.code)
        if self.NAME != "beat_machine":         # the drum starter's file keeps its gestures: no box has those parts
            self.assertEqual([self.p["moves"]["shake"], self.p["moves"]["tap"]], ["none", "none"])
            self.assertEqual(set(self.p["hand"]["swipe_" + d] for d in ("up", "down", "left", "right")), {"none"})

    def test_student_code_is_short_and_plain(self):
        lines = self.code.split("\n")
        self.assertLess(len(lines), self.MAX_CODE_LINES)
        self.assertLess(max(len(line) for line in lines), 110)
        for bad in ("\u2014", "\u2013", "import math", "import random", "lambda", "try:", "sleep", "while True"):
            self.assertNotIn(bad, self.code)

    def test_half_a_minute_of_every_pad_the_beat_and_the_knobs_with_demo_lock_off_then_on(self):
        b = self.boot()
        start = b.now
        key(b, "PLAY")
        for locked in (False, True):
            b.send(**{"set": "demo_lock", "v": locked})
            for _ in range(2):
                for n in range(16):
                    tap(b, n)
                    b.run(0.25)
                for knob in range(3):                    # a sweep of each knob: a locked box ignores it
                    for v in (0.0, 0.5, 1.0, 0.3):
                        b.hw.turn_knob(knob, v)
                        b.run(0.06)
                b.run(2)
            self.assertTrue(b.engine.beat.playing)
        self.assertGreaterEqual(b.now - start, 30)
        self.assertEqual(problems(b), [])
        self.assertFalse(hooks.paused())
        self.assertGreater(len(b.hw.played), 64 + self.BEAT_HITS)    # every pad press, and the beat under it


class DrumMachine(SameClicks, unittest.TestCase):
    NAME, PATHS = "beat_machine", STARTERS["beat_machine"]


class MelodicSynth(SameClicks, unittest.TestCase):
    NAME, PATHS = "melodic_synth", STARTERS["melodic_synth"]


class EffectsProcessor(SameClicks, unittest.TestCase):
    NAME, PATHS = "effects_box", STARTERS["effects_box"]


class MelodyGame(SameClicks, unittest.TestCase):
    NAME, PATHS = "rhythm_game", STARTERS["rhythm_game"]
    MAX_CODE_LINES = 80                   # the game also coordinates playback, input and scoring
    BEAT_HITS = 50                         # every other bar is the player's, with only the count-in


class FallbackSynth(SameClicks, unittest.TestCase):
    NAME, PATHS, OLD = "melodic_synth", FALLBACKS["melodic_synth"], True


class FallbackEffects(SameClicks, unittest.TestCase):
    NAME, PATHS, OLD = "effects_box", FALLBACKS["effects_box"], True


class ProjectNameTest(unittest.TestCase):
    def test_project_names(self):
        names = [json.loads(read(paths[0]))["name"] for paths in STARTERS.values()]
        self.assertEqual(names, ["Starter beat machine", "Melodic synth", "Effects processor", "Melody game"])


class MelodicSynthTest(unittest.TestCase):
    def setUp(self):
        self.paths = STARTERS["melodic_synth"]
        self.project = projectmod.load(read(self.paths[0]))[0]

    def test_16_notes_of_one_recipe_low_to_high(self):
        sounds = self.project["sounds"]
        self.assertEqual(list(sounds), ["n%d" % (i + 1) for i in range(16)])
        self.assertEqual(self.project["pads"], list(sounds))
        self.assertEqual([s["pitch"] for s in sounds.values()], SCALE_HZ)
        recipes = [dict(s, pitch=0) for s in sounds.values()]
        self.assertTrue(all(r == recipes[0] for r in recipes))
        r = recipes[0]
        self.assertEqual((r["wave"], r["attack_ms"], r["decay_ms"], r["tone_hz"], r["layer"], r["choke"]),
                         ("triangle", 4, 600, 3000, None, None))
        self.assertEqual(self.project["beat"]["tempo"], 100)

    def test_knobs(self):
        self.assertEqual(self.project["knobs"], {"tone": {"target": "all.tone_hz", "min": 400, "max": 9000},
                                                 "decay": {"target": "all.decay_ms", "min": 80, "max": 1200},
                                                 "fx": {"target": "fx.echo.mix", "min": 0, "max": 0.5}})

    def test_the_starter_code_tunes_the_pads_to_the_pitches_the_file_already_has(self):
        """So a box that only booted is not a box somebody changed."""
        b = boot(self.paths)
        self.addCleanup(b.close)
        self.assertEqual(b.engine.project["sounds"], self.project["sounds"])

    def test_wave_root_and_scale_change_every_pad_and_a_team_sound_stays(self):
        """Also when every copy of a starter value in the file is replaced, as find and replace does."""
        code = read(self.paths[1]).replace('"triangle"', '"saw"').replace("ROOT = 110", "ROOT = 220")
        code = code.replace("[0, 3, 5, 7, 10]", "[0, 2, 4, 5, 7, 9, 11]")
        raw = json.loads(read(self.paths[0]))
        raw["sounds"]["ours"] = {"wave": "square", "pitch": 333}
        raw["pads"][11] = "ours"
        b = SimBox(project_text=json.dumps(raw), my_box_text=code)
        self.addCleanup(b.close)
        b.run(1.7)
        sounds = b.engine.project["sounds"]
        self.assertEqual(sounds["n1"]["pitch"], 220)
        self.assertEqual(sounds["n8"]["pitch"], 440)
        self.assertEqual(sounds["n16"]["wave"], "saw")
        self.assertEqual((sounds["ours"]["wave"], sounds["ours"]["pitch"]), ("square", 333))
        self.assertEqual(problems(b), [])

    def test_root_moves_every_note_by_the_same_amount(self):
        b = SimBox(project_text=read(self.paths[0]), my_box_text=read(self.paths[1]).replace("ROOT = 110", "ROOT = 220"))
        self.addCleanup(b.close)
        b.run(1.7)
        for i, hz in enumerate(SCALE_HZ):
            self.assertAlmostEqual(b.engine.project["sounds"]["n%d" % (i + 1)]["pitch"], 2 * hz, delta=0.02)

    def test_an_edit_on_the_sounds_page_is_still_there_after_save_to_box(self):
        b = boot(self.paths)
        self.addCleanup(b.close)
        for setting, v in (("pitch", 300), ("wave", "square"), ("decay_ms", 100)):
            b.send(**{"set": "sounds.n1." + setting, "v": v})
        b.send(cmd="save")
        b.reboot()                                        # Save to box ends in a restart
        b.run(1.7)
        n1 = b.engine.project["sounds"]["n1"]
        self.assertEqual((n1["pitch"], n1["wave"], n1["decay_ms"]), (300, "square", 100))
        b.send(**{"set": "sounds.n1.pitch", "v": 400})
        b.hw.press_key("SHIFT")
        b.run(0.03)
        key(b, "SOUND")                                   # puts the picked sound, n1, back as saved
        b.hw.release_key("SHIFT")
        b.run(0.03)
        self.assertEqual((n1["pitch"], n1["wave"]), (300, "square"))

    def test_a_new_root_keeps_waves_from_the_sounds_page_and_a_new_wave_keeps_pitches(self):
        raw = json.loads(read(self.paths[0]))
        raw["sounds"]["n5"].update(pitch=300, wave="square")
        for old, new, want in (("ROOT = 110", "ROOT = 220", (392, "square")), ('"triangle"', '"saw"', (300, "saw"))):
            b = SimBox(project_text=json.dumps(raw), my_box_text=read(self.paths[1]).replace(old, new))
            self.addCleanup(b.close)
            b.run(1.7)
            n5 = b.engine.project["sounds"]["n5"]
            self.assertEqual((round(n5["pitch"]), n5["wave"]), want)

    def test_a_chord_rings(self):
        b = boot(self.paths)
        self.addCleanup(b.close)
        for n in (0, 3, 5, 7):
            b.hw.press_pad(n)
            b.run(0.03)                                   # two pads under one thumb within 25 ms count as a brush
        self.assertEqual(len(b.hw.played), 4)
        self.assertEqual([notes for notes in b.hw.released if notes], [])


class EffectsBoxTest(unittest.TestCase):
    def setUp(self):
        self.box = boot(STARTERS["effects_box"])
        self.addCleanup(self.box.close)
        self.p = self.box.engine.project
        self.fx = self.p["fx"]
        self.played = []
        play_sound = self.box.engine.play_sound
        self.box.engine.play_sound = lambda name: (self.played.append(name), play_sound(name))

    def state(self):
        e = self.fx["echo"]
        return self.fx["drive"], self.fx["crush"], e["mix"], e["feedback"], e["time_ms"]

    def test_sounds(self):
        self.assertIsNone(self.p["sounds"]["pluck"]["layer"])
        self.assertEqual(self.p["pads"][0], "pluck")
        self.assertEqual(self.p["pads"][12:], ["dry", "crunch", "space", "zap"])
        for name in ("dry", "crunch", "space"):
            self.assertEqual(self.p["sounds"][name]["volume"], 0)
        for name in self.p["pads"][:12]:
            self.assertGreater(self.p["sounds"][name]["volume"], 0)

    def test_knobs(self):
        self.assertEqual(self.p["knobs"], {"tone": {"target": "fx.drive", "min": 0, "max": 0.8},
                                           "decay": {"target": "fx.crush", "min": 0, "max": 0.6},
                                           "fx": {"target": "fx.echo.mix", "min": 0, "max": 0.5}})

    def test_each_button_shows_its_name_and_plays_the_last_dry_sound_again(self):
        tap(self.box, 2)
        for n, word in ((12, "DRY"), (13, "CRUNCH"), (14, "SPACE")):
            del self.played[:]
            tap(self.box, n)
            self.assertEqual(shown(self.box), word)
            self.assertEqual(self.played, [word.lower(), "bass"])

    def test_a_recording_is_not_played_again_because_no_effect_reaches_it(self):
        raw = json.loads(read(STARTERS["effects_box"][0]))
        raw["sounds"]["ours"] = {"wave": "clip", "clip": "ours.wav"}
        raw["pads"][11] = "ours"
        self.box.close()
        self.box = b = SimBox(project_text=json.dumps(raw), my_box_text=read(STARTERS["effects_box"][1]))
        self.addCleanup(b.close)
        b.run(1.7)
        tap(b, 2)
        tap(b, 11)
        self.assertEqual(len(b.hw.clips), 1)
        hits = len(b.hw.played)
        for n in (12, 13, 14):
            tap(b, n)
        self.assertEqual(len(b.hw.clips), 1)
        self.assertEqual(len(b.hw.played), hits + 6)      # each one: its silent label, and the bass again
        self.assertEqual(problems(b), [])

    def test_live_records_the_press_but_not_the_effect(self):
        """The starter says so in a comment: the loop plays the label, which is silent, and leaves the effect alone."""
        key(self.box, "PLAY")
        self.box.hw.press_key("LIVE")
        self.box.run(0.3)
        tap(self.box, 13)
        self.box.hw.release_key("LIVE")
        self.box.run(0.03)
        self.assertIn("x", self.box.engine.beat.pattern()["crunch"])
        tap(self.box, 12)
        dry = self.state()
        del self.played[:]
        for _ in range(100):
            self.box.run(0.05)
            self.assertEqual(self.state(), dry)
        self.assertIn("crunch", self.played)
        self.assertIn("LIVE records sounds, not effects.", read(STARTERS["effects_box"][1]))

    def test_before_any_dry_sound_it_plays_pad_1(self):
        tap(self.box, 13)
        self.assertEqual(self.played, ["crunch", "pluck"])

    def test_a_button_gives_the_same_effect_whatever_came_before(self):
        seen = {}
        for order in ((12, 13, 14), (14, 13, 12), (13, 12, 14, 13)):
            self.box.hw.turn_knob(2, 0.0)
            for n in order:
                for knob in range(3):                    # knobs move between two buttons
                    for v in (0.0, 1.0, 0.4):
                        self.box.hw.turn_knob(knob, v)
                        self.box.run(0.05)
                tap(self.box, n)
                self.assertEqual(seen.setdefault(n, self.state()), self.state())
        self.assertEqual(len(set(seen.values())), 3)

    def test_dry_is_dry_and_leaves_no_old_echo(self):
        tap(self.box, 14)
        tap(self.box, 12)
        self.assertEqual(self.state()[:4], (0, 0, mapping.ECHO_QUIET, 0))
        self.assertEqual(self.box.hw.dirt, {"drive": 0, "crush": 0})

    def test_the_buttons_work_with_demo_lock_on_and_the_beat_playing(self):
        self.box.send(**{"set": "demo_lock", "v": True})
        key(self.box, "PLAY")
        tap(self.box, 13)
        self.assertGreater(self.box.hw.dirt["drive"], 0)
        tap(self.box, 12)
        self.assertEqual(self.box.hw.dirt["drive"], 0)

    def test_a_resting_knob_does_not_undo_a_button(self):
        self.box.hw.turn_knob(0, 0.0)
        self.box.run(0.1)
        self.box.hw.turn_knob(0, 0.25)                    # knob 1 has the drive now
        self.box.run(0.1)
        tap(self.box, 13)
        before = self.state()
        self.box.run(1)
        self.assertEqual(self.state(), before)

    def test_one_crash_pauses_one_button(self):
        code = read(STARTERS["effects_box"][1]).replace('again("CRUNCH")', 'agian("CRUNCH")')
        self.box.close()
        self.box = SimBox(project_text=read(STARTERS["effects_box"][0]), my_box_text=code)
        self.addCleanup(self.box.close)
        self.box.run(1.7)
        tap(self.box, 13)
        self.assertEqual(len(self.box.link.messages("err")), 1)
        for n, word in ((12, "DRY"), (14, "SPACE"), (15, "DROP!")):
            self.box.run(3)
            tap(self.box, n)
            self.assertEqual(shown(self.box), word)


class FallbackTest(unittest.TestCase):
    def test_they_use_nothing_new(self):
        for paths in FALLBACKS.values():
            for new in ("box.effects", ".wave", "knobs.one", "knobs.two", "knobs.three", "box.api"):
                self.assertNotIn(new, read(paths[1]))
            self.assertNotIn('"all.', read(paths[0]))

    def test_the_real_starters_would_not_work_there(self):
        """The old engine stand-in really is missing the new parts."""
        with OldEngine():
            self.assertFalse(hasattr(box, "effects"))
            self.assertIsNone(mapping.resolve("all.tone_hz", "n1"))
            b = boot(STARTERS["effects_box"])
            self.addCleanup(b.close)
            tap(b, 12)
            self.assertEqual(len(b.link.messages("err")), 1)
            b.close()
        self.assertTrue(hasattr(box, "effects"))

    def test_only_the_listed_things_differ_from_the_real_starters(self):
        real = json.loads(read(STARTERS["melodic_synth"][0]))
        spare = json.loads(read(FALLBACKS["melodic_synth"][0]))
        self.assertEqual([spare["knobs"][k].pop("target") for k in ("tone", "decay")],
                         ["selected.tone_hz", "selected.decay_ms"])
        for k in ("tone", "decay"):
            real["knobs"][k].pop("target")
        self.assertEqual(real, spare)
        real, spare = read(STARTERS["effects_box"][0]), read(FALLBACKS["effects_box"][0])
        self.assertEqual(json.loads(real.replace("crunch", "chop")), json.loads(spare))

    def test_the_synth_tunes_its_pads(self):
        with OldEngine():
            b = boot(FALLBACKS["melodic_synth"])
            self.addCleanup(b.close)
            self.assertEqual([b.engine.project["sounds"]["n%d" % (i + 1)]["pitch"] for i in range(16)], SCALE_HZ)
            b.close()

    def test_the_synth_keeps_an_edit_from_the_sounds_page(self):
        with OldEngine():
            raw = json.loads(read(FALLBACKS["melodic_synth"][0]))
            raw["sounds"]["n5"]["pitch"] = 300
            b = SimBox(project_text=json.dumps(raw), my_box_text=read(FALLBACKS["melodic_synth"][1]))
            self.addCleanup(b.close)
            b.run(1.7)
            self.assertEqual(b.engine.project["sounds"]["n5"]["pitch"], 300)
            b.close()
            code = read(FALLBACKS["melodic_synth"][1]).replace("ROOT = 110", "ROOT = 220")
            b = SimBox(project_text=json.dumps(raw), my_box_text=code)
            self.addCleanup(b.close)
            b.run(1.7)
            self.assertEqual(b.engine.project["sounds"]["n5"]["pitch"], 392)
            b.close()

    def test_a_save_while_chop_is_on_is_not_for_ever(self):
        with OldEngine():
            b = boot(FALLBACKS["effects_box"])
            self.addCleanup(b.close)
            tap(b, 13)
            b.send(cmd="save")
            b.reboot()
            b.run(1.7)
            sounds = b.engine.project["sounds"]
            self.assertEqual((sounds["bass"]["decay_ms"], sounds["hat"]["decay_ms"]), (60, 40))
            tap(b, 12)
            self.assertGreaterEqual(sounds["bass"]["decay_ms"], 200)
            self.assertEqual(sounds["hat"]["decay_ms"], 40)
            b.close()

    def test_the_effects_buttons(self):
        with OldEngine():
            b = boot(FALLBACKS["effects_box"])
            self.addCleanup(b.close)
            sounds = b.engine.project["sounds"]
            start = {name: (s["decay_ms"], s["fx"]) for name, s in sounds.items()}
            tap(b, 2)
            seen = {}
            for n, word in ((14, "SPACE"), (13, "CHOP"), (12, "DRY"), (13, "CHOP"), (14, "SPACE")):
                tap(b, n)
                self.assertEqual(shown(b), word)
                now = {name: (s["decay_ms"], s["fx"]) for name, s in sounds.items()}
                self.assertEqual(seen.setdefault(word, now), now)
            self.assertEqual({k: (round(d), f) for k, (d, f) in seen["DRY"].items()}, start)
            self.assertGreater(seen["SPACE"]["bass"][1], 0)
            self.assertAlmostEqual(seen["CHOP"]["bass"][0], 60)
            self.assertEqual(seen["CHOP"]["zap"], start["zap"])
            b.close()


class LevelTest(unittest.TestCase):
    """About as loud as each other, so no team wins or loses the room on volume (firmware/tools/starter_levels.py)."""

    @classmethod
    def setUpClass(cls):
        cls.levels = {name: starter_levels.measure(path) for name, path in starter_levels.STARTERS.items()}

    def test_within_3_db_of_the_drum_machine(self):
        drum = self.levels["drum machine"]
        for name, m in self.levels.items():
            for what in ("rms", "speaker"):                  # all of it, and what a small speaker plays
                with self.subTest(starter=name, what=what):
                    self.assertLess(abs(m[what] - drum[what]), 3)

    def test_nothing_is_squeezed_hard(self):
        for name, m in self.levels.items():
            self.assertLess(m["peak"], -1.0, name)

    def test_a_choked_note_stops_as_it_does_on_the_box(self):
        """Every note lets go in 20 ms (sound.RELEASE_S, the kit's release_ms), so the closed hat cuts the open hat.
        The closed hat is silent here, so what is left after the cut is the open hat's tail."""
        project = starter_levels.load(DRUM[0])
        project["beat"]["patterns"] = [{"hat_open": "x...............", "hat_closed": ".x.............."}]
        project["sounds"]["hat_closed"]["volume"] = 0
        self.assertEqual(project["sounds"]["hat_closed"]["choke"], project["sounds"]["hat_open"]["choke"])
        step = int(round(60.0 / project["beat"]["tempo"] / 4 * starter_levels.RATE))
        after = slice(step + int(0.021 * starter_levels.RATE), 2 * step)
        choked = starter_levels.pattern_audio(project)[after]
        self.assertEqual(max(abs(v) for v in choked), 0)
        for name in ("hat_closed", "hat_open"):
            project["sounds"][name]["choke"] = None
        self.assertGreater(max(abs(v) for v in starter_levels.pattern_audio(project)[after]), 100)

    def test_the_fallbacks_play_the_same_beat(self):
        for name, label in (("melodic_synth", "melodic synth"), ("effects_box", "effects processor")):
            self.assertEqual(starter_levels.measure(FALLBACKS[name][0])["rms"], self.levels[label]["rms"])


if __name__ == "__main__":
    unittest.main()
