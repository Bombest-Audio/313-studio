"""The drum kit: sounds/kit/kit.json and its WAV tables (lib/box/kit.py, sound.py, engine.py).
Most tests use the tiny kit in fixtures/kit (fixtures/make_kit.py writes it). The last class checks the real kit the
box ships with, when it is there. Run from the repo root: python3 -m unittest discover -s firmware/tests -v"""
import array
import json
import os
import shutil
import sys
import tempfile
import unittest
import wave
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from boxcase import ROOT  # noqa: E402
from sim import fake_synthio  # noqa: E402
from sim.simbox import KIT as REAL_KIT, SimBox  # noqa: E402
from box import kit as kitmod  # noqa: E402
from box import project as projectmod  # noqa: E402
from box import sound, validate  # noqa: E402

FIXTURE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "fixtures", "kit")
RATE = 22050
BLOCK_S = 256 / RATE


def read(path):
    with open(path) as f:
        return f.read()


INDEX = kitmod.parse(read(os.path.join(FIXTURE, "kit.json")))
VOICES = INDEX["voices"]


def kit_project(**sounds):
    """A project whose sounds are kit drums. sounds: name -> recipe (or the drum name for a plain one)."""
    sounds = sounds or {"kick": "kick", "snare": "snare", "hat_closed": "hat_closed", "hat_open": "hat_open"}
    out = {}
    for name, r in sounds.items():
        out[name] = {"wave": "kit", "kit": r, "volume": 0.8} if isinstance(r, str) else r
    for name in ("hat_closed", "hat_open"):
        if name in out:
            out[name].setdefault("choke", "hats")
    beat = {"patterns": [{"kick": "x...x...x...x..."}]} if "kick" in out else {}
    return json.dumps({"format": 1, "name": "Kit test", "sounds": out, "pads": list(out), "beat": beat})


class TableLoader(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.dir)

    def wav(self, name, samples, rate=RATE, channels=1, width=2):
        path = os.path.join(self.dir, name)
        with wave.open(path, "wb") as w:
            w.setnchannels(channels)
            w.setsampwidth(width)
            w.setframerate(rate)
            w.writeframes(array.array("h", samples).tobytes() if width == 2 else bytes(len(samples)))
        return path

    def test_a_table_is_read_into_an_array_of_exactly_its_samples(self):
        samples = [0, 0, 1, -1, 32767, -32768, 1234]
        got = kitmod.read_table(self.wav("t.wav", samples), len(samples))
        self.assertIsInstance(got, array.array)
        self.assertEqual(got.typecode, "h")
        self.assertEqual(list(got), samples)

    def test_it_reads_straight_into_the_array(self):
        """readinto, so the box never holds the bytes and the samples at once."""
        path = self.wav("t.wav", [5] * 300)
        real_open = open
        seen = []

        class Spy:
            def __init__(self, f):
                self.f = f

            def __getattr__(self, name):
                return getattr(self.f, name)

            def __enter__(self):
                return self

            def __exit__(self, *a):
                self.f.close()

            def readinto(self, buf):
                seen.append(len(buf))
                return self.f.readinto(buf)

        with mock.patch("builtins.open", lambda p, m="r": Spy(real_open(p, m))):
            kitmod.read_table(path, 300)
        self.assertEqual(seen, [300])

    def test_wav_format_extension_is_skipped_with_its_padding(self):
        path = self.wav("t.wav", [3, -4])
        with open(path, "rb") as f:
            data = bytearray(f.read())
        data[4:8] = (len(data) + 4 - 8).to_bytes(4, "little")
        data[16:20] = (19).to_bytes(4, "little")
        data[36:36] = b"\0" * 4
        with open(path, "wb") as f:
            f.write(data)
        self.assertEqual(list(kitmod.read_table(path, 2)), [3, -4])

    def test_corrupt_format_size_does_not_control_the_read_allocation(self):
        path = self.wav("t.wav", [3, -4])
        with open(path, "r+b") as f:
            f.seek(16)
            f.write(b"\xff" * 4)

        real_open = open

        class BoundedRead:
            def __init__(self, name, mode):
                self.file = real_open(name, mode)

            def __enter__(self):
                return self

            def __exit__(self, *args):
                self.file.close()

            def read(self, size):
                if not 0 <= size <= 16:
                    raise AssertionError("read size came from the file header")
                return self.file.read(size)

            def seek(self, *args):
                return self.file.seek(*args)

        with mock.patch("builtins.open", BoundedRead):
            with self.assertRaisesRegex(kitmod.KitError, "chunk outside the RIFF data"):
                kitmod.read_table(path, 2)

    def test_a_table_of_the_wrong_length_is_refused(self):
        with self.assertRaises(kitmod.KitError) as caught:
            kitmod.read_table(self.wav("t.wav", [1] * 10), 12)
        self.assertIn("kit.json says 12", str(caught.exception))

    def test_a_table_at_another_rate_or_stereo_is_refused(self):
        for kw in ({"rate": 44100}, {"channels": 2}):
            with self.subTest(**kw):
                with self.assertRaises(kitmod.KitError):
                    kitmod.read_table(self.wav("t.wav", [1] * 10, **kw), 10 if "rate" in kw else 5)

    def test_a_file_that_is_not_a_wav_is_refused(self):
        path = os.path.join(self.dir, "t.wav")
        with open(path, "wb") as f:
            f.write(b"not a wav at all, honest")
        with self.assertRaises(kitmod.KitError):
            kitmod.read_table(path, 4)

    def test_only_the_tables_asked_for_are_loaded(self):
        got = kitmod.load_tables(INDEX, FIXTURE + "/", kitmod.tables_for(INDEX, ["kick"]))
        self.assertEqual(set(got), {"kick_body"})
        got = kitmod.load_tables(INDEX, FIXTURE + "/", kitmod.tables_for(INDEX, ["hat_open"]), got)
        self.assertEqual(set(got), {"kick_body", "noise_a", "noise_b"})     # rings count too

    def test_a_pool_holds_every_table_in_one_array(self):
        """One allocation for the whole kit: each table is a slice of the same block, with the same samples."""
        want = kitmod.tables_for(INDEX, ["kick", "hat_open"])
        pooled = kitmod.load_pool(INDEX, FIXTURE + "/", want)
        alone = kitmod.load_tables(INDEX, FIXTURE + "/", want)
        self.assertEqual(set(pooled), set(want))
        for name in want:
            self.assertIsInstance(pooled[name], memoryview)
            self.assertEqual(list(pooled[name]), list(alone[name]))
        blocks = {id(v.obj) for v in pooled.values()}
        self.assertEqual(len(blocks), 1)

    def test_a_pool_skips_tables_already_loaded(self):
        have = kitmod.load_tables(INDEX, FIXTURE + "/", kitmod.tables_for(INDEX, ["kick"]))
        first = have["kick_body"]
        kitmod.load_pool(INDEX, FIXTURE + "/", kitmod.tables_for(INDEX, ["kick", "hat_open"]), have)
        self.assertIs(have["kick_body"], first)
        self.assertEqual(set(have), {"kick_body", "noise_a", "noise_b"})

    def test_zeros_makes_n_samples(self):
        for n in (0, 1, 4096):
            z = kitmod.zeros(n)
            self.assertEqual((len(z), z.typecode), (n, "h"))


class KitFile(unittest.TestCase):
    def raw(self):
        return json.loads(read(os.path.join(FIXTURE, "kit.json")))

    def test_the_fixture_parses_into_plain_data(self):
        self.assertEqual(kitmod.names(VOICES), ["hat_closed", "hat_open", "kick", "snare"])
        self.assertEqual(VOICES["hat_open"]["choke"], "hats")
        self.assertIsInstance(VOICES["kick"]["notes"][0]["amp"]["table"], array.array)

    def test_a_broken_file_is_refused_with_the_part_that_is_wrong(self):
        cases = []
        r = self.raw()
        r["voices"]["kick"]["notes"][0]["table"] = "nope"
        cases.append((r, "voices.kick.notes[0].table"))
        r = self.raw()
        r["voices"]["snare"]["notes"][1]["filter"]["mode"] = "PEAK"
        cases.append((r, "voices.snare.notes[1].filter.mode"))
        r = self.raw()
        r["tables"]["kick_body"]["loop_end"] = 999999
        cases.append((r, "tables.kick_body"))
        r = self.raw()
        r["rate"] = 44100
        cases.append((r, "rate"))
        r = self.raw()
        r["tables"]["kick_body"]["file"] = "../../boot.py"
        cases.append((r, "tables.kick_body.file"))
        r = self.raw()
        r["voices"]["kick"]["notes"][0]["table"] = ["kick_body"]      # a list can't be looked up: no TypeError
        cases.append((r, "voices.kick.notes[0].table"))
        r = self.raw()
        r["voices"]["kick"]["notes"][0]["ring"] = {"table": {}, "hz": 28.53}
        cases.append((r, "voices.kick.notes[0].ring"))
        for raw, where in cases:
            with self.subTest(where=where):
                with self.assertRaises(kitmod.KitError) as caught:
                    kitmod.parse(json.dumps(raw))
                self.assertIn(where, str(caught.exception))
        with self.assertRaises(kitmod.KitError):
            kitmod.parse("{not json")

    def test_a_ring_needs_a_main_table_of_4_or_more(self):
        r = self.raw()
        r["tables"]["tiny"] = {"file": "tiny.wav", "length": 3, "loop_start": 0, "loop_end": 3}
        r["voices"]["kick"]["notes"][0].update(table="tiny", ring={"table": "noise_b", "hz": 28.53})
        with self.assertRaises(kitmod.KitError) as caught:
            kitmod.parse(json.dumps(r))
        self.assertIn("ring", str(caught.exception))

    def test_a_filter_above_9700_hz_is_held_there(self):
        r = self.raw()
        r["voices"]["snare"]["notes"][1]["filter"]["hz"] = 11000
        self.assertEqual(kitmod.parse(json.dumps(r))["voices"]["snare"]["notes"][1]["filter"]["hz"], 9700)


class ClosedList(unittest.TestCase):
    def load(self, sounds):
        return projectmod.load(json.dumps({"sounds": sounds}), VOICES)

    def test_a_drum_not_in_the_kit_is_named_with_the_closest_one(self):
        p, errors = self.load({"a": {"wave": "kit", "kit": "snar"}})
        self.assertEqual(p["sounds"]["a"]["kit"], "snare")
        self.assertEqual(errors, ['sounds.a.kit "snar" is not a drum in the kit. Did you mean "snare"?'])

    def test_spaces_and_capitals_still_find_the_drum(self):
        self.assertEqual(kitmod.closest("Hat Open", VOICES), "hat_open")

    def test_a_kit_sound_with_no_drum_says_so(self):
        p, errors = self.load({"a": {"wave": "kit"}})
        self.assertTrue(any("should name a drum" in e for e in errors), errors)

    def test_pitch_and_decay_default_to_the_drum_as_baked(self):
        p, errors = self.load({"a": {"wave": "kit", "kit": "kick"}})
        self.assertEqual(errors, [])
        self.assertEqual((p["sounds"]["a"]["pitch"], p["sounds"]["a"]["decay_ms"]), (60.0, 300))

    def test_a_kit_drum_has_no_layer(self):
        p, errors = self.load({"a": {"wave": "kit", "kit": "kick", "layer": {"wave": "noise"}}})
        self.assertIsNone(p["sounds"]["a"]["layer"])
        self.assertTrue(any("no layer" in e for e in errors))

    def test_without_a_kit_the_name_is_kept(self):
        """A box with no kit loaded keeps the file as it is (it plays a blip), so a save does not lose the drum."""
        p, errors = projectmod.load(json.dumps({"sounds": {"a": {"wave": "kit", "kit": "whatever"}}}))
        self.assertEqual((p["sounds"]["a"]["kit"], errors), ("whatever", []))

    def test_the_app_cannot_set_a_drum_the_kit_does_not_have(self):
        p, _ = self.load({"a": {"wave": "kit", "kit": "kick"}})
        err, _ = validate.checked_value(p, "sounds.a.kit", "kik", VOICES)
        self.assertEqual(err, 'sounds.a.kit "kik" is not a drum in the kit. Did you mean "kick"?')
        self.assertEqual(validate.checked_value(p, "sounds.a.kit", "snare", VOICES), (None, "snare"))
        err, _ = validate.checked_value(p, "sounds.a.kit", 3, VOICES)
        self.assertIn("should be text", err)

    def test_a_sound_can_become_a_drum_in_two_sets(self):
        """The app sends the wave, then the drum: the first half alone is not refused."""
        p, _ = self.load({"a": {"wave": "sine", "pitch": 220}})
        self.assertEqual(validate.checked_value(p, "sounds.a.wave", "kit", VOICES), (None, "kit"))
        p["sounds"]["a"]["wave"] = "kit"
        self.assertEqual(validate.checked_value(p, "sounds.a.kit", "clap" if "clap" in VOICES else "kick", VOICES)[0],
                         None)


class RecipeMath(unittest.TestCase):
    def notes(self, **recipe):
        return kitmod.notes(INDEX, dict({"wave": "kit", "kit": "snare", "volume": 1.0}, **recipe))

    def test_pitch_is_a_ratio_on_every_note_but_not_the_ring(self):
        base = self.notes(pitch=180)
        up = self.notes(pitch=270)
        for b, u in zip(base, up):
            self.assertAlmostEqual(u["frequency"], b["frequency"] * 1.5)
            self.assertEqual(u["ring"], b["ring"])

    def test_the_ratio_stays_within_an_octave(self):
        self.assertEqual(kitmod.ratio(10, 180), 0.5)
        self.assertEqual(kitmod.ratio(5000, 180), 2.0)
        self.assertEqual(kitmod.ratio(None, 180), 1.0)

    def test_decay_only_shortens(self):
        self.assertEqual(kitmod.cut_ms(100, 250), 100)
        self.assertIsNone(kitmod.cut_ms(250, 250))
        self.assertIsNone(kitmod.cut_ms(4000, 250))

    def test_tone_is_a_low_pass_on_notes_without_their_own_filter(self):
        body, wires = self.notes(tone_hz=20000)
        self.assertEqual(body["filter"], {"mode": "LOW_PASS", "hz": 9700, "q": 0.7})
        self.assertEqual(wires["filter"]["mode"], "BAND_PASS")             # its own filter stays
        self.assertIsNone(self.notes(tone_hz=0)[0]["filter"])

    def test_volume_multiplies_the_voice_and_note_levels(self):
        body, wires = self.notes(volume=0.5)
        self.assertAlmostEqual(body["amplitude"], 0.8 * 1.0 * 0.5)          # voice 0.8, note 1.0
        amp = VOICES["snare"]["notes"][1]["amp"]
        self.assertAlmostEqual(wires["amplitude"]["scale"], amp["scale"] * 0.8 * 0.7 * 0.5)

    def test_an_lfo_never_reads_before_its_table(self):
        lfo = {"table": array.array("h", [1, 0]), "rate": 10.0, "scale": 1.0, "offset": 0.0, "phase_offset": -0.5}
        po = kitmod.first_read_phase(lfo)
        self.assertGreaterEqual(10.0 * 256 / RATE + po, 0)
        lfo["phase_offset"] = 0.0
        self.assertEqual(kitmod.first_read_phase(lfo), 0.0)

    def test_a_drum_the_kit_does_not_have_gives_no_notes(self):
        self.assertIsNone(self.notes(kit="banjo"))
        self.assertIsNone(kitmod.notes(None, {"kit": "kick"}))


class KitBox(unittest.TestCase):
    """The engine with the fixture kit on its pretend disk."""
    KIT = FIXTURE
    PROJECT = None

    def setUp(self):
        self.box = SimBox(project_text=self.PROJECT or kit_project(), kit=self.KIT)
        self.addCleanup(self.box.close)
        self.engine = self.box.engine
        self.hw = self.box.hw
        self.box.run(1.7)

    def logs(self):
        return [m["log"] for m in self.box.link.messages("log")]

    def hit(self, name):
        self.engine.play_sound(name)
        return self.hw.played[-1]


class PlayingAKit(KitBox):
    def test_running_out_of_memory_reading_the_index_marks_it_unusable(self):
        with mock.patch("builtins.open", side_effect=MemoryError("kit too large")):
            self.assertEqual(self.engine._load_kit_index(), (None, ("kit too large", True)))

    def test_a_hit_plays_the_baked_table_with_its_loop_points(self):
        note = self.hit("kick")[0]
        t = INDEX["tables"]["kick_body"]
        self.assertIs(note.settings["waveform"], self.engine.kit_tables["kick_body"])
        self.assertEqual((note.settings["waveform_loop_start"], note.settings["waveform_loop_end"]),
                         (t["loop_start"], t["loop_end"]))
        self.assertAlmostEqual(note.frequency, RATE / 32)
        env = note.settings["envelope"].settings
        self.assertEqual((env["attack_time"], env["sustain_level"]), (0.0, 0))
        self.assertAlmostEqual(env["decay_time"], 0.4)
        self.assertIsInstance(note.settings["amplitude"], fake_synthio.LFO)
        self.assertIsInstance(note.settings["bend"], fake_synthio.LFO)

    def test_ring_noise_notes_get_their_ring_and_filter(self):
        body, wires = self.hit("snare")
        self.assertNotIn("ring_waveform", body.settings)
        self.assertIs(wires.settings["ring_waveform"], self.engine.kit_tables["noise_b"])
        self.assertAlmostEqual(wires.settings["ring_frequency"], 28.53)
        self.assertEqual(wires.settings["filter"].args[0], "band_pass")

    def test_the_kit_lfos_keep_their_phase_offset_and_read_from_the_start(self):
        amp = self.hit("kick")[0].settings["amplitude"]
        self.assertLess(amp.settings["phase_offset"], 0)
        self.assertGreaterEqual(amp.first_read(), 0)
        self.assertLess(amp.first_read(), 0.001)

    def test_only_the_tables_the_project_plays_are_loaded(self):
        self.assertEqual(set(self.engine.kit_tables), {"kick_body", "snare_body", "noise_a", "noise_b"})

    def test_kit_ring_noise_does_not_repeat_within_half_a_second(self):
        from test_noise_sounds import correlation, repeat_lags
        wires = self.hit("snare")[1]
        x = fake_synthio.dds_samples(wires, RATE // 2)
        self.assertLess(max(correlation(x, lag) for lag in repeat_lags(wires)), 0.1)


class OnlyTheKick(KitBox):
    PROJECT = kit_project(kick="kick")

    def test_a_drum_the_project_does_not_play_has_no_table_in_memory(self):
        self.assertEqual(set(self.engine.kit_tables), {"kick_body"})

    def test_a_drum_set_from_the_app_is_loaded_then_not_on_the_hit(self):
        self.box.send(set="sounds.kick.kit", v="snare")
        self.assertIn("noise_b", self.engine.kit_tables)
        with mock.patch.object(kitmod, "read_table", side_effect=AssertionError("read on a hit")):
            notes = self.hit("kick")
        self.assertEqual(len(notes), 2)

    def test_the_app_is_told_the_closest_drum(self):
        self.box.send(set="sounds.kick.kit", v="snaer")
        ack = self.box.link.messages("ack")[-1]
        self.assertFalse(ack["ok"])
        self.assertIn('Did you mean "snare"?', ack["error"])

    def test_pitch_and_decay_start_at_the_drum_as_baked(self):
        kick = self.engine.project["sounds"]["kick"]
        self.assertEqual((kick["pitch"], kick["decay_ms"]), (60.0, 300))


class ChokeAndCut(KitBox):
    def test_a_choke_releases_the_other_hat_within_two_blocks(self):
        open_notes = self.hit("hat_open")
        self.hit("hat_closed")
        self.assertIn(open_notes, self.hw.released)
        for note in open_notes:
            self.assertLessEqual(note.settings["envelope"].settings["release_time"], 2 * BLOCK_S)

    def test_a_re_hit_releases_the_last_one(self):
        first = self.hit("kick")
        self.hit("kick")
        self.assertIn(first, self.hw.released)

    def test_a_shorter_decay_lets_go_on_time_without_waiting(self):
        self.engine.project["sounds"]["kick"]["decay_ms"] = 100
        notes = self.hit("kick")
        self.box.run(0.08)
        self.assertNotIn(notes, self.hw.released)
        self.box.run(0.04)
        self.assertIn(notes, self.hw.released)

    def test_its_echo_copy_lets_go_too(self):
        sounds = self.engine.project["sounds"]
        sounds["kick"]["decay_ms"] = 50
        sounds["kick"]["fx"] = 0.5
        self.hit("kick")
        copy = self.hw.sent[-1]
        self.box.run(0.1)
        self.assertIn(copy, self.hw.send_released)

    def test_a_longer_decay_plays_as_baked(self):
        self.engine.project["sounds"]["kick"]["decay_ms"] = 3000
        notes = self.hit("kick")
        self.box.run(1.0)
        self.assertNotIn(notes, self.hw.released)


class NoKit(KitBox):
    """The box must keep playing when the kit is missing or broken: kit drums play a blip, said once."""
    KIT = None

    def test_kit_drums_play_a_short_blip(self):
        notes = self.hit("kick")
        self.assertEqual(len(notes), 1)
        self.assertIs(notes[0].settings["waveform"], sound.WAVES["sine"])
        self.assertLessEqual(notes[0].settings["envelope"].settings["decay_time"], 0.2)

    def test_it_says_so_once(self):
        self.hit("kick")
        self.hit("snare")
        said = [t for t in self.logs() if "kit" in t]
        self.assertEqual(len(said), 1, said)
        self.assertIn("blip", said[0])

    def test_the_beat_keeps_playing(self):
        self.box.send(cmd="beat", action="play")
        self.box.run(2.0)
        self.assertGreaterEqual(len(self.hw.played), 4)                     # the kick on every beat


class BrokenKit(KitBox):
    def setUp(self):
        self.KIT = tempfile.mkdtemp()
        shutil.rmtree(self.KIT)
        shutil.copytree(FIXTURE, self.KIT)
        self.addCleanup(shutil.rmtree, self.KIT)
        with open(os.path.join(self.KIT, "kit.json"), "w") as f:
            f.write('{"version": 1, "rate": 22050, "tables": {}')
        super().setUp()

    def test_a_broken_kit_json_is_said_once_and_the_box_plays_on(self):
        self.assertIsNone(self.engine.kit)
        said = [t for t in self.logs() if "kit" in t]
        self.assertEqual(len(said), 1, said)
        self.assertIn("not valid JSON", said[0])
        self.assertEqual(len(self.hit("snare")), 1)


class MissingTable(KitBox):
    def setUp(self):
        self.KIT = tempfile.mkdtemp()
        shutil.rmtree(self.KIT)
        shutil.copytree(FIXTURE, self.KIT)
        self.addCleanup(shutil.rmtree, self.KIT)
        os.remove(os.path.join(self.KIT, "snare_body.wav"))
        super().setUp()

    def test_the_drums_that_lost_a_table_blip_and_the_rest_play(self):
        self.assertEqual(len(self.hit("snare")), 1)                          # the blip
        self.assertIs(self.hit("kick")[0].settings["waveform"], self.engine.kit_tables["kick_body"])
        self.assertEqual(len([t for t in self.logs() if "kit" in t]), 1)


@unittest.skipUnless(os.path.exists(os.path.join(REAL_KIT, "kit.json")), "the real kit is not baked yet")
class RealKit(unittest.TestCase):
    """The kit the box ships with, and the starter project that plays it."""

    @classmethod
    def setUpClass(cls):
        cls.index = kitmod.parse(read(os.path.join(REAL_KIT, "kit.json")))

    def test_it_has_the_sixteen_starter_drums(self):
        with open(os.path.join(ROOT, "CIRCUITPY", "project.json")) as f:
            starter = json.load(f)
        self.assertEqual(set(kitmod.names(self.index["voices"])), set(starter["sounds"]))
        for name, recipe in starter["sounds"].items():
            self.assertEqual((recipe["wave"], recipe["kit"]), ("kit", name))
            self.assertNotIn("layer", recipe)

    def test_the_starter_loads_without_a_warning(self):
        p, errors = projectmod.load(read(os.path.join(ROOT, "CIRCUITPY", "project.json")), self.index["voices"])
        self.assertEqual(errors, [])
        self.assertEqual(p["sounds"]["hat_open"]["choke"], p["sounds"]["hat_closed"]["choke"])

    def test_every_table_loads(self):
        tables = kitmod.load_tables(self.index, REAL_KIT + "/", set(self.index["tables"]))
        for name, t in self.index["tables"].items():
            self.assertEqual(len(tables[name]), t["length"])

    def test_every_drum_builds_its_notes(self):
        tables = kitmod.load_tables(self.index, REAL_KIT + "/", set(self.index["tables"]))
        sound.use_kit(self.index, tables)
        self.addCleanup(sound.use_kit, None, {})
        for name in self.index["voices"]:
            with self.subTest(drum=name):
                notes = sound.notes_for({"wave": "kit", "kit": name, "volume": 1.0, "tone_hz": 0}, None)
                self.assertEqual(len(notes), len(self.index["voices"][name]["notes"]))
                for n in notes:
                    if isinstance(n.settings["amplitude"], fake_synthio.LFO):
                        self.assertGreaterEqual(n.settings["amplitude"].first_read(), 0)

    def test_the_noise_notes_do_not_repeat_within_half_a_second(self):
        from test_noise_sounds import correlation, repeat_lags
        tables = kitmod.load_tables(self.index, REAL_KIT + "/", set(self.index["tables"]))
        sound.use_kit(self.index, tables)
        self.addCleanup(sound.use_kit, None, {})
        notes = sound.notes_for({"wave": "kit", "kit": "hat_open", "volume": 1.0, "tone_hz": 0}, None)
        ringed = [n for n in notes if "ring_waveform" in n.settings and n.settings["waveform"] is tables.get("noise_a")]
        self.assertTrue(ringed)
        x = fake_synthio.dds_samples(ringed[0], RATE // 2)
        self.assertLess(max(correlation(x, lag) for lag in repeat_lags(ringed[0])), 0.1)


class LevelTool(unittest.TestCase):
    """firmware/tools/starter_levels.py learns a kit drum from its preview render."""

    def setUp(self):
        sys.path.insert(0, os.path.join(ROOT, "tools"))
        import starter_levels
        self.levels = starter_levels
        self.previews = os.path.join(os.path.dirname(FIXTURE), "sounds-preview")

    def hit(self, **recipe):
        r = dict({"wave": "kit", "kit": "kick", "volume": 1.0, "pitch": 60.0, "decay_ms": 300}, **recipe)
        return self.levels.kit_hit(r, FIXTURE, self.previews)

    def test_volume_scales_the_preview(self):
        full, half = self.hit(), self.hit(volume=0.5)
        self.assertEqual(len(full), len(half))
        self.assertAlmostEqual(max(half), max(full) / 2)

    def test_pitch_reads_the_preview_faster(self):
        self.assertAlmostEqual(len(self.hit(pitch=120.0)), len(self.hit()) / 2, delta=1)
        self.assertEqual(len(self.hit(pitch=1000.0)), len(self.hit(pitch=120.0)))      # held to an octave

    def test_a_short_decay_lets_go(self):
        cut = self.hit(decay_ms=40)
        self.assertEqual(len(cut), int(0.04 * RATE) + int(0.02 * RATE))
        self.assertEqual(cut[-1], 0)

    def test_a_drum_defaults_to_its_root_and_length_when_the_tool_loads_a_project(self):
        path = os.path.join(tempfile.mkdtemp(), "p.json")
        self.addCleanup(shutil.rmtree, os.path.dirname(path))
        with open(path, "w") as f:
            f.write(kit_project(kick="kick"))
        p = self.levels.load(path, FIXTURE)
        self.assertEqual((p["sounds"]["kick"]["pitch"], p["sounds"]["kick"]["decay_ms"]), (60.0, 300))


UPY = os.path.join(ROOT, "tools", "drumlab", "out", "upy-build", "upy-box")
RUN_BOX = os.path.join(ROOT, "tools", "drumlab", "boxsim", "run_box.py")


@unittest.skipUnless(os.path.exists(os.path.join(REAL_KIT, "kit.json")) and os.access(UPY, os.X_OK),
                     "needs the real kit and the fork's unix build (drumlab/out/upy-build/upy-box)")
class RealSynthio(unittest.TestCase):
    """The same check in the real synthio maths: the fork's micropython plays the kit's ring noise (boxsim)."""

    def test_ring_noise_does_not_repeat_within_half_a_second(self):
        import subprocess
        from test_noise_sounds import correlation
        index = kitmod.parse(read(os.path.join(REAL_KIT, "kit.json")))
        tables = {k: {"path": os.path.join(REAL_KIT, t["file"]), "loop_start": t["loop_start"],
                      "loop_end": t["loop_end"], "length": t["length"]} for k, t in index["tables"].items()}
        note = {"table": "noise_a", "frequency": RATE / 4096, "amplitude": 1.0, "bend": None, "filter": None,
                "envelope": {"attack": 0.0, "decay": 2.0, "sustain": 0.0, "release": 0.02},
                "ring": {"table": "noise_b", "hz": 28.53}}
        plan = {"rate": RATE, "length": RATE // 2, "tables": tables, "chokes": {},
                "voices": {"v": {"choke": None, "notes": [note]}}, "events": [{"sample": 0, "voice": "v"}]}
        work = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, work)
        with open(os.path.join(work, "plan.json"), "w") as f:
            json.dump(plan, f)
        out = os.path.join(work, "out.raw")
        subprocess.run([UPY, "-X", "heapsize=32M", RUN_BOX, os.path.join(work, "plan.json"), out], check=True,
                       capture_output=True, timeout=60)
        with open(out, "rb") as f:
            x = list(array.array("h", f.read()))[256:]                    # past the first block's level change
        lags = [4096, 8192] + [int(round(k * RATE / 28.53)) + d for k in range(1, 10) for d in (-1, 0, 1)]
        self.assertLess(max(correlation(x, lag) for lag in lags if lag < len(x) - 1000), 0.1)


if __name__ == "__main__":
    unittest.main()
