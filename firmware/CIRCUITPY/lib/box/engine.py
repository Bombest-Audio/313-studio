# The 313 engine: loads project.json and my_box.py, then runs the main loop forever.
# Order each pass: live-link commands -> inputs (built-in behaviour, then team hooks) -> beat -> timers ->
# knob/sensor mappings -> sensor stream -> screen. CircuitPython only (hardware); logic lives in the pure modules.
import random
import sys
import time

import box
from . import api, hooks, mapping
from . import project as projectmod
from .controls import Controls
from .link import Link

PROJECT_PATH = "/project.json"
SENSOR_STREAM_S = 0.05      # 20 Hz while the app watches
MAP_S = 0.02                # 50 Hz knob/tilt mappings
SCREEN_S = 0.1


class Engine:
    def __init__(self):
        self.link = Link()
        self.project, errors = self._load_project()
        self.beat = box.beat
        self.beat.load(self.project["beat"])
        self.beat.on_change = self._beat_changed
        self.controls = Controls()
        self.playing_notes = {}            # sound name -> notes, so a re-hit or choke releases cleanly
        self.message = ("", 0)             # (text, until)
        self._knob_boot = [None, None, None]
        self._knob_applied = [None, None, None]
        self._tilt_smooth = [None, None]
        self._tilt_base = {}               # pitch path -> pitch before tilt took over
        self._next_map = 0
        self._next_stream = 0
        self._next_screen = 0
        self._last_step_sent = -1
        from .hw import Hardware
        self.hw = Hardware(self.log)
        self.display = None
        if self.hw.i2c:
            from .display import Display
            self.display = Display(self.hw.i2c, self.log)
        self.hw.set_volume(self.project["volume"])
        self._apply_fx()
        api.bind(self)
        for e in errors:
            self.log("project: " + e)
        self._load_hooks()
        self.screen_text(self.project["screen"]["boot_text"], 1.5)
        self.send_hello()

    # ---------- setup ----------
    def _load_project(self):
        try:
            with open(PROJECT_PATH) as f:
                return projectmod.load(f.read())
        except OSError:
            return projectmod.default_project(), ["no project.json on the box; using the fallback"]

    def _load_hooks(self):
        hooks.reset()
        sys.modules.pop("my_box", None)
        try:
            import my_box  # noqa: F401  (registers hooks by decorating)
        except ImportError as e:
            if "my_box" not in str(e):
                self._import_error(e)
        except Exception as e:  # noqa: BLE001  team code
            self._import_error(e)
        hooks.fire_start()

    def _import_error(self, e):
        text = hooks.format_exc(e)
        hooks.errors.append(("my_box.py", hooks.error_line(text), text))

    def log(self, text):
        print(text)
        self.link.send({"log": text})

    def send_hello(self):
        self.link.send({"hello": {"engine": box.VERSION, "format": projectmod.FORMAT,
                                  "project": self.project["name"], "sounds": list(self.project["sounds"]),
                                  "hooks": hooks.summary(), "usb_power": self.hw.on_usb_power(),
                                  "addons": list(self.hw.addons)}})

    # ---------- called by the box API (api.py) ----------
    def set_sound(self, name, key, value):
        projectmod.set_path(self.project, "sounds.%s.%s" % (name, key), value)

    def play_sound(self, name):
        recipe = self.project["sounds"].get(name)
        if recipe is None:
            return
        if recipe["wave"] == "clip" and recipe.get("clip"):
            self.hw.play_clip("/sounds/" + recipe["clip"])
            return
        from .sound import notes_for
        old = self.playing_notes.get(name)
        if old:
            self.hw.release_notes(old)
        group = recipe.get("choke")
        if group:
            for other, notes in self.playing_notes.items():
                if other != name and self.project["sounds"].get(other, {}).get("choke") == group:
                    self.hw.release_notes(notes)
        notes = notes_for(recipe, self.hw.synth)
        self.playing_notes[name] = notes
        self.hw.play_notes(notes)

    def snapshot(self):
        p = projectmod.clone(self.project)
        p["beat"] = self.beat.dump()
        return p

    def save(self):
        """Write the current project to /project.json (boot.py made the filesystem writable). Returns True on success."""
        import json
        try:
            with open(PROJECT_PATH + ".tmp", "w") as f:
                f.write(json.dumps(self.snapshot()))
            import os
            try:
                os.remove(PROJECT_PATH)            # FAT can't rename over an existing file
            except OSError:
                pass
            os.rename(PROJECT_PATH + ".tmp", PROJECT_PATH)
            self.screen_text("SAVED", 1)
            return True
        except OSError as e:
            self.log("save failed: %s (is the USB drive showing? then the box can't write)" % e)
            self.screen_text("NO SAVE", 1.5)
            return False

    def assign_pad(self, n, name):
        if 0 <= n < projectmod.PAD_COUNT and (name is None or name in self.project["sounds"]):
            self.project["pads"][n] = name

    def screen_text(self, text, seconds):
        self.message = (text, time.monotonic() + seconds)

    def selected_sound(self):
        return self.project["pads"][self.controls.selected_pad]

    # ---------- main loop ----------
    def run(self):
        while True:
            now = time.monotonic()
            for msg in self.link.poll():
                self._command(msg)
            for ev in self.hw.poll(now):
                self._input(ev, now)
            for step, sounds in self.beat.tick(now):
                for name in sounds:
                    if name not in self.controls.muted:
                        self.play_sound(name)
            hooks.run_timers(now)
            if now >= self._next_map:
                self._next_map = now + MAP_S
                self._map_controls()
            if self.link.watching and now >= self._next_stream:
                self._next_stream = now + SENSOR_STREAM_S
                self._stream()
            if hooks.errors:
                for hook, line, text in hooks.errors:
                    self.link.send({"err": {"hook": hook, "line": line, "text": text}})
                    print(text)
                    self.screen_text("ERR L%s" % (line or "?"), 2)
                del hooks.errors[:]
            if self.display and now >= self._next_screen:
                self._next_screen = now + SCREEN_S
                self._draw(now)

    def _input(self, ev, now):
        kind = ev[0]
        if kind == "pad":
            n, down = ev[1], ev[2]
            self.link.event("pad", n=n, on=down)
            if down:
                for action in self.controls.pad_down(n, self.project["pads"], now):
                    self._do(action, now)
                hooks.fire_pad(n)
                if self.project["midi"]["enabled"]:
                    self.hw.midi_send(0x90, self.project["midi"]["pad_notes"][n], 100, self.project["midi"]["channel"])
            else:
                hooks.fire_release(n)
                if self.project["midi"]["enabled"]:
                    self.hw.midi_send(0x80, self.project["midi"]["pad_notes"][n], 0, self.project["midi"]["channel"])
        elif kind == "key":
            name, down = ev[1], ev[2]
            self.link.event("key", name=name, on=down)
            actions = self.controls.key_down(name, now) if down else self.controls.key_up(name, now)
            for action in actions:
                self._do(action, now)
            if down:
                hooks.fire_key(name)
        elif kind == "swipe":
            self.link.event("swipe", dir=ev[1])
            self._gesture_action(self.project["hand"].get("swipe_" + ev[1], "none"), now)
            hooks.fire_swipe(ev[1])
        elif kind == "shake":
            self.link.event("shake")
            self._gesture_action(self.project["moves"].get("shake", "none"), now)
            hooks.fire_shake()
        elif kind == "tap":
            self.link.event("tap")
            self._gesture_action(self.project["moves"].get("tap", "none"), now)
            hooks.fire_tap()

    def _do(self, action, now):
        op = action[0]
        if op == "play_pad":
            name = self.project["pads"][action[1]]
            if name:
                self.play_sound(name)
        elif op == "transport":
            if self.controls.shift:            # SHIFT + PLAY saves what was played in on the box
                self.save()
            else:
                self.beat.toggle_play(now)
        elif op == "select_sound":
            self.screen_text((self.selected_sound() or "-").upper(), 1)
        elif op == "select_pattern":
            self.beat.select(action[1])
            self.screen_text("PAT %d" % (action[1] + 1), 1)
        elif op == "toggle_step":
            self.beat.toggle(action[1], action[2])
        elif op == "mute":
            self.screen_text(("MUTE " if action[2] else "ON ") + action[1].upper(), 1)
        elif op == "tempo":
            self.beat.tempo = action[1]
        elif op == "record":
            step = self.beat.step if self.beat.playing and self.beat.step >= 0 else 0
            self.beat.set_step(action[1], step, True)
        elif op == "mode":
            self.screen_text(action[1] or "", 0.8)

    def _gesture_action(self, name, now):
        if name == "tempo_up":
            self.beat.tempo += 5
        elif name == "tempo_down":
            self.beat.tempo -= 5
        elif name == "next_pattern":
            self.beat.next_pattern()
        elif name == "prev_pattern":
            self.beat.prev_pattern()
        elif name == "randomize":
            names = [n for n in self.project["pads"][:8] if n]
            self.beat.randomize(names, random.random)
        elif name == "clear":
            self.beat.clear()
        elif name == "toggle_play":
            self.beat.toggle_play(now)

    # ---------- mappings ----------
    def _apply(self, target, value):
        path = mapping.resolve(target, self.selected_sound())
        if not path:
            return
        if path == "beat.tempo":
            self.beat.tempo = value
        elif path == "beat.swing":
            self.beat.swing = max(0.0, min(0.6, value))
        else:
            projectmod.set_path(self.project, path, value)
            if path == "volume":
                self.hw.set_volume(value)
            elif path.startswith("fx."):
                self._apply_fx()

    def _apply_fx(self):
        echo = self.project["fx"]["echo"]
        self.hw.set_echo(mix=echo["mix"], time_ms=echo["time_ms"], feedback=echo["feedback"])

    def _map_controls(self):
        for i, key in enumerate(("tone", "decay", "fx")):
            raw = self.hw.knob(i)
            if self._knob_boot[i] is None:
                self._knob_boot[i] = raw                   # pickup: ignore a knob until it actually moves
                continue
            if self._knob_applied[i] is None and abs(raw - self._knob_boot[i]) < 0.03:
                continue
            spec = self.project["knobs"][key]
            value = mapping.knob_value(raw, spec)
            if mapping.changed_enough(self._knob_applied[i], value, spec.get("min", 0), spec.get("max", 1)):
                self._knob_applied[i] = value
                self._apply(spec.get("target", "none"), value)
                self.link.event("knob", k=key, v=round(raw, 3))
        moves = self.project["moves"]
        if moves.get("when", "shift") == "always" or self.controls.shift:
            tx, ty = self.hw.tilt()
            for axis, raw in ((0, tx), (1, ty)):
                spec = moves["tilt_x" if axis == 0 else "tilt_y"]
                if spec.get("target", "none") == "none":
                    continue
                self._tilt_smooth[axis] = mapping.smooth(self._tilt_smooth[axis], raw)
                path = mapping.resolve(spec["target"], self.selected_sound())
                base = None
                if path and path.endswith(".pitch"):       # tilt bends pitch in semitones around where it started
                    name = path.split(".")[1]
                    base = self._tilt_base.setdefault(path, self.project["sounds"][name]["pitch"])
                self._apply(spec["target"], mapping.tilt_value(self._tilt_smooth[axis], spec, base))
        dist = self.project["hand"].get("distance", {})
        if dist.get("target", "none") != "none":
            self._apply(dist["target"], mapping.knob_value(self.hw.proximity(), dist))

    def _stream(self):
        tx, ty = self.hw.tilt()
        self.link.send({"s": {"tilt": [round(tx, 2), round(ty, 2)], "prox": round(self.hw.proximity(), 2),
                              "light": round(self.hw.light(), 2),
                              "knobs": [round(self.hw.knob(i), 3) for i in range(3)]}})
        if self.beat.playing and self.beat.step != self._last_step_sent:
            self._last_step_sent = self.beat.step
            self.link.send({"step": self.beat.step, "pattern": self.beat.current})

    def _beat_changed(self, field):
        if self.link.watching:
            self.link.send({"beat": field})

    # ---------- live-link commands from the app (docs/live-link.md) ----------
    def _command(self, msg):
        cmd = msg.get("cmd")
        if cmd == "hello":
            self.send_hello()
        elif cmd == "watch":
            self.link.watching = bool(msg.get("on", True))
        elif cmd == "play":
            self.play_sound(msg.get("sound", ""))
        elif cmd == "beat":
            action = msg.get("action")
            if action == "play":
                self.beat.play(time.monotonic())
            elif action == "stop":
                self.beat.stop()
        elif cmd == "pad":
            self.assign_pad(int(msg.get("n", -1)), msg.get("sound"))
        elif cmd == "dump":                    # the app pulls edits made on the box (STEP mode, LIVE recording)
            self.link.send({"project": self.snapshot()})
        elif cmd == "save":
            self.link.send({"saved": self.save()})
        elif "set" in msg:
            path, value = msg["set"], msg.get("v")
            if path.startswith("beat.patterns") or path in ("beat.tempo", "beat.swing", "beat.current"):
                err = self._set_beat(path, value)
            else:
                err = projectmod.set_path(self.project, path, value)
                if not err and path.startswith("fx."):
                    self._apply_fx()
                if not err and path == "volume":
                    self.hw.set_volume(value)
            self.link.send({"ack": path, "ok": err is None, "error": err})

    def _set_beat(self, path, value):
        if path == "beat.tempo":
            self.beat.tempo = value
        elif path == "beat.swing":
            self.beat.swing = max(0.0, min(0.6, float(value)))
        elif path == "beat.current":
            self.beat.select(value)
        else:                                   # beat.patterns.<i>.<sound> = "x...x..."
            parts = path.split(".")
            if len(parts) != 4:
                return "use beat.patterns.<index>.<sound>"
            i, sound = int(parts[2]), parts[3]
            if sound not in self.project["sounds"]:
                return "no sound called " + sound
            while len(self.beat.patterns) <= i:
                self.beat.patterns.append({})
            self.beat.patterns[i][sound] = projectmod.normalize_pattern({sound: value}, [sound], [], path).get(sound, "." * 16)
        return None

    # ---------- screen ----------
    def _draw(self, now):
        text, until = self.message
        sel = self.selected_sound() or "-"
        if now >= until:
            text = sel.upper().replace("_", " ")
        mode = self.controls.mode or ("LIVE" if self.controls.live else "")
        top = "PAT %d  %d BPM %s" % (self.beat.current + 1, self.beat.tempo, mode)
        steps = [self.beat.is_on(sel, s) for s in range(16)] if sel != "-" else [False] * 16
        self.display.show(top, text, steps, self.beat.step if self.beat.playing else -1)
