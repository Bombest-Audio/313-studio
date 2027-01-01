# The pretend box the app runs inside the page (sim/web.py): clock, sounds and fresh imports.
import binascii
import json
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from sim.web import NotOnTheBox, WebBox  # noqa: E402


def messages(text):
    return [json.loads(line[5:]) for line in text.split("\r\n") if line.startswith("@313 ")]


class WebBoxTest(unittest.TestCase):
    def setUp(self):
        self.flag = sys.dont_write_bytecode
        self.web = None
        self.wall = 1000.0

    def tearDown(self):
        sys.dont_write_bytecode = self.flag
        if self.web:
            self.web.box.close()

    def start(self, files=None):
        self.web = WebBox(files)
        return self.run_for(4000)                # past the boot

    def run_for(self, ms, every=10):
        out = ""
        for _ in range(int(ms / every)):
            self.wall += every
            out += self.web.step(self.wall)
        return messages(out)

    def send(self, **command):
        self.web.write("@313 " + json.dumps(command) + "\n")

    def save(self, name, text):
        data = text.encode()
        port = self.web
        port.write("\x03\x03")
        port.write("\r")
        port.write("\x01")
        port.write('import os, binascii\n_f = open("/%s.tmp", "wb")\x04' % name)
        port.write('_f.write(binascii.a2b_base64("%s"))\x04' % binascii.b2a_base64(data, newline=False).decode())
        port.write('_f.close()\n_n = os.stat("/%s.tmp")[6]\nassert _n == %d, "size mismatch %%d" %% _n\ntry:\n'
                   '    os.remove("/%s")\nexcept OSError:\n    pass\nos.rename("/%s.tmp", "/%s")\nprint("saved", _n)\x04'
                   % (name, len(data), name, name, name))
        port.write("\x02")
        port.write("\x04")

    def test_a_pad_is_heard_with_its_recipe(self):
        self.start()
        self.send(hand={"pad": 0, "on": True})
        heard = [m["heard"] for m in self.run_for(50) if "heard" in m]
        self.assertEqual(len(heard), 1)
        self.assertFalse(heard[0]["beat"])
        self.assertIn("pitch", heard[0]["recipe"])

    def test_a_hold_pad_is_heard_with_its_pad_and_let_go_when_it_comes_up(self):
        project = {"sounds": {"pad": {"wave": "saw", "note": "C3", "hold": True, "release_ms": 300}},
                   "pads": ["pad"]}
        self.start({"/project.json": json.dumps(project).encode()})
        self.send(hand={"pad": 0, "on": True})
        heard = [m["heard"] for m in self.run_for(50) if "heard" in m]
        self.assertEqual([h["pad"] for h in heard], [0])
        self.assertTrue(heard[0]["recipe"]["hold"])
        self.send(hand={"pad": 0, "on": False})
        gone = [m["let_go"] for m in self.run_for(50) if "let_go" in m]
        self.assertEqual([g["pad"] for g in gone], [0])

    def test_a_note_played_from_code_is_heard_at_that_pitch(self):
        self.start({"/my_box.py": b'import box\n\n\n@box.on_pad\ndef hit(n):\n    box.sounds["kick"].play("A3")\n'})
        self.send(hand={"pad": 0, "on": True})
        heard = [m["heard"] for m in self.run_for(50) if "heard" in m]
        self.assertIn(220.0, [h["recipe"]["pitch"] for h in heard])

    def test_an_erased_recording_stops_and_is_not_heard_again(self):
        project = {"sounds": {"slot1": {"wave": "clip", "clip": "slot1.wav"}}, "pads": ["slot1"]}
        code = (b"import box\n\n\n@box.on_pad\ndef hit(n):\n    if n == 5:\n        box.sounds['slot1'].erase()\n")
        self.start({"/project.json": json.dumps(project).encode(), "/my_box.py": code, "/sounds/slot1.wav": b"RIFF"})

        def hit(pad):
            self.send(hand={"pad": pad, "on": True})
            out = self.run_for(50)
            self.send(hand={"pad": pad, "on": False})
            return out + self.run_for(200)
        self.assertEqual([m["heard"]["sound"] for m in hit(0) if "heard" in m], ["slot1"])
        self.assertEqual([m["let_go"]["sound"] for m in hit(5) if "let_go" in m and "sound" in m["let_go"]], ["slot1"])
        self.assertEqual([m for m in hit(0) if "heard" in m], [])

    def test_stopping_a_recording_stops_every_alias_of_its_file(self):
        project = {"sounds": {"first": {"wave": "clip", "clip": "take.wav"},
                              "second": {"wave": "clip", "clip": "take.wav"},
                              "third": {"wave": "clip", "clip": "other.wav"}}, "pads": ["first"]}
        self.start({"/project.json": json.dumps(project).encode()})
        self.web.box.engine.stop_sound("second")
        out = self.run_for(50)
        self.assertEqual({m["let_go"]["sound"] for m in out if "let_go" in m}, {"first", "second"})

    def test_virtual_knob_starts_at_the_saved_volume(self):
        self.start()
        project = self.web.box.engine.project
        project["volume"] = 0.23
        self.save("project.json", json.dumps(project))
        self.run_for(4000)
        self.send(hand={"pad": 0, "on": True})
        heard = [m["heard"] for m in self.run_for(50) if "heard" in m]
        self.assertAlmostEqual(heard[0]["volume"], 0.23)

    def test_a_sound_is_heard_with_the_effects_it_goes_through(self):
        self.start({"/my_box.py": b"import box\n\n\n@box.on_pad\ndef hit(n):\n    box.effects.set(drive=0.6, lofi=0.4, "
                                  b"echo=0.3)\n"})
        self.send(hand={"pad": 0, "on": True})
        self.send(hand={"pad": 2, "on": True})          # under the other thumb, so it is not taken for a brush
        heard = [m["heard"] for m in self.run_for(50) if "heard" in m]
        self.assertEqual([h["dirt"] for h in heard], [{"drive": 0, "crush": 0}, {"drive": 0.6, "crush": 0.4}])
        self.assertEqual([h["echo"]["mix"] for h in heard], [0, 0.3])

    def test_the_beat_is_heard_on_time_by_the_pages_clock(self):
        self.start()
        self.send(cmd="beat", action="play")
        at = [m["heard"]["at"] for m in self.run_for(4000) if "heard" in m and m["heard"]["beat"]]
        steps = sorted(set(round(t) for t in at))
        self.assertGreater(len(steps), 10)
        for t in steps:                          # 120 BPM: a step is 125 ms, so every hit is a multiple of it apart
            off = (t - steps[0]) % 125
            self.assertLessEqual(min(off, 125 - off), 2)
        self.assertLess(abs(steps[-1] - self.wall), 300)

    def test_a_page_that_slept_does_not_play_the_missed_steps(self):
        self.start()
        self.send(cmd="beat", action="play")
        self.run_for(500)
        self.wall += 60000
        out = messages(self.web.step(self.wall))
        self.assertLess(len([m for m in out if "heard" in m]), 6)

    def test_a_save_runs_the_new_code_even_twice_in_a_second(self):
        self.start()
        for word in ("AAAA", "BBBB"):
            self.save("my_box.py", "import box\n@box.on_start\ndef go():\n    print('%s')\n    box.screen.text('%s')\n" % (word, word))
            out = self.run_for(6000)
            self.assertIn("hello", json.dumps(out))
            self.assertIn(word, self.web.box.read_disk("my_box.py").decode())
            self.assertIn(word, sys.modules["my_box"].__loader__.get_source("my_box"))

    def test_every_key_still_works_after_a_save(self):
        self.start()
        self.save("my_box.py", "import box\n")
        self.run_for(4000)
        for name in ("SOUND", "PATTERN", "TEMPO", "STEP", "MUTE", "PLAY", "SHIFT", "LIVE"):
            for on in (True, False):
                self.send(hand={"key": name, "on": on})
                keys = [m for m in self.run_for(100) if m.get("ev") == "key"]
                self.assertEqual([(m["name"], m["on"]) for m in keys], [(name, on)])

    def test_a_crash_names_the_line(self):
        self.start()
        self.save("my_box.py", "import box\n@box.on_pad\ndef hit(n):\n    box.beat.tempoo += 5\n")
        self.run_for(5000)
        self.send(hand={"pad": 0, "on": True})
        errors = [m["err"] for m in self.run_for(200) if "err" in m]
        self.assertEqual(errors[0]["line"], 4)
        self.assertIn("tempoo", errors[0]["text"])

    def test_it_starts_from_the_files_it_is_given(self):
        hello = self.start({"/my_box.py": b"import box\n@box.on_pad\ndef mine(n):\n    pass\n", "/sounds/clap.wav": b"RIFF"})
        self.assertTrue(any("hello" in m for m in hello))
        self.assertEqual(self.web.box.read_disk("sounds/clap.wav"), b"RIFF")
        self.assertIn(b"def mine", self.web.box.read_disk("my_box.py"))

    def test_the_kept_messages_do_not_grow_for_ever(self):
        self.start()
        self.send(cmd="watch", on=True)
        self.send(cmd="beat", action="play")
        self.run_for(60000)
        self.assertLess(len(self.web.box.link.sent), 600)

    def test_browser_modules_are_not_on_the_box(self):
        with self.assertRaises(ImportError):
            NotOnTheBox().find_spec("js")
        with self.assertRaises(ImportError):
            NotOnTheBox().find_spec("urllib.request")
        self.assertIsNone(NotOnTheBox().find_spec("random"))


if __name__ == "__main__":
    unittest.main()
