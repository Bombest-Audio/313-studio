# The 313 engine: loads project.json and my_box.py, then runs the main loop forever.
# Order each pass: live-link commands -> inputs (built-in behaviour, then team hooks) -> beat -> timers ->
# knob/sensor mappings -> sensor stream -> screen. CircuitPython only (hardware); logic lives in the pure modules.
# Time inside the engine is whole milliseconds (small ints), never a float: see clock.py.
import os
import random
import sys

import box
from . import api, hooks, mapping, mic
from . import project as projectmod
from .controls import Controls
from .link import Link

PROJECT_PATH = "/project.json"
SENSOR_STREAM_MS = 50       # 20 Hz while the app watches
MAP_MS = 20                 # 50 Hz knob/tilt mappings
SCREEN_MS = 100
SCREEN_LATE_MS = 200     # while the beat plays, the screen waits for a step to be sent (see display.py), but never longer
SPLASH_S = 1.5              # how long the boot text and logo stay up (screen_text takes seconds, like box.text)
KNOB_PICKUP = 0.03          # a knob must move this far before it takes over
MIDI_NOTE_ON = 0x90
MIDI_NOTE_OFF = 0x80
MIDI_VELOCITY = 100
TEMPO_NUDGE = 5             # BPM per tempo key press
KNOB_NAMES = ("tone", "decay", "fx")
KNOB_SHOW_S = 1.0           # how long the screen shows a knob's new value
MODE_LABELS = {"PATTERN": "PATRN"}   # the status line has room for 5 letters after the tempo
BLINK_MS = 250


def box_clock():
    """The real box's clock: whole ms as a small int, no memory used per read. See clock.py for why."""
    import supervisor
    from .clock import make_clock

    return make_clock(supervisor.ticks_ms)


class Engine:
    def __init__(self, hardware=None, link=None, root="", clock=None, display=None):
        """On the box, call Engine() with no arguments. The simulator passes its own hardware, link and a folder
        (root) that stands in for the box's filesystem, so the same engine code runs on a computer.
        clock gives the time in whole ms; the simulator passes its own so tests don't wait."""
        self.root = root
        self.clock = clock or box_clock()
        self.link = link or Link()
        self.project, errors = self._load_project()
        self.beat = box.beat
        self.beat.load(self.project["beat"])
        self.beat.stop()                   # a restart always begins stopped (matters on a computer, where box.beat lives on)
        self.beat.on_change = self._beat_changed
        self.controls = Controls()
        self.controls.locked = self.project["demo_lock"]
        self.playing_notes = {}            # sound name -> notes, so a re-hit or choke releases cleanly
        self.message = ("", 0)             # (text, until)
        self._knob_boot = [None, None, None]
        self._knob_applied = [None, None, None]
        self._knob_layer = "normal"
        self._bend_base = {}               # SHIFT + TONE: sound name -> pitch when the bend began
        self._skip_once = {}               # LIVE: sound -> upcoming step it was just recorded on (already heard)
        self._tilt_smooth = [None, None]
        self._tilt_base = {}               # pitch path -> pitch before tilt took over
        self._next_map = 0
        self._next_stream = 0
        self._next_screen = 0
        self._screen_due = 0               # when a waiting screen change must be sent, or 0 if none waits
        self._last_step_sent = -1
        if hardware is None:
            from .hw import Hardware
            hardware = Hardware(self.log)
        self.hw = hardware
        self.display = display             # the simulator passes its own; on the box this is built from the I2C bus
        if display is None and self.hw.i2c:
            from .display import Display
            self.display = Display(self.hw.i2c, self.log)
        self.hw.set_volume(self.project["volume"])
        self._apply_fx()
        api.bind(self)
        for e in errors:
            self.log("project: " + e)
        self._load_hooks()
        self.screen_text(self.project["screen"]["boot_text"], SPLASH_S)
        self._logo_until = 0
        if self.display and self.project["screen"]["logo"]:
            self.display.show_logo(self.project["screen"]["logo"])
            self._logo_until = self.clock() + int(SPLASH_S * 1000)
        self.send_hello()

    # ---------- setup ----------
    def _load_project(self):
        try:
            with open(self.root + PROJECT_PATH) as f:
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
            self.hw.play_clip(self.root + "/sounds/" + recipe["clip"])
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
            with open(self.root + PROJECT_PATH + ".tmp", "w") as f:
                f.write(json.dumps(self.snapshot()))
            try:
                os.remove(self.root + PROJECT_PATH)            # FAT can't rename over an existing file
            except OSError:
                pass
            os.rename(self.root + PROJECT_PATH + ".tmp", self.root + PROJECT_PATH)
            self.screen_text("SAVED", 1)
            return True
        except OSError as e:
            self.log("save failed: %s (is the USB drive showing? then the box can't write)" % e)
            self.screen_text("NO SAVE", SPLASH_S)
            return False

    def assign_pad(self, n, name):
        if 0 <= n < projectmod.PAD_COUNT and (name is None or name in self.project["sounds"]):
            self.project["pads"][n] = name

    def screen_text(self, text, seconds):
        self.message = (text, self.clock() + int(seconds * 1000))

    def selected_sound(self):
        return self.project["pads"][self.controls.selected_pad]

    # ---------- main loop ----------
    def run(self):
        while True:
            self.tick(self.clock())

    def tick(self, now):
        """One pass of the main loop. `now` is the time in whole ms (from clock.py)."""
        for msg in self.link.poll():
            self._command(msg)
        for ev in self.hw.poll(now):
            self._input(ev, now)
        stepped = self._play_beat_sounds(now)
        hooks.run_timers(now)
        if now >= self._next_map:
            self._next_map = now + MAP_MS
            self._map_controls()
        if self.link.watching and now >= self._next_stream:
            self._next_stream = now + SENSOR_STREAM_MS
            self._stream()
        self._report_team_code_errors()
        if self.display:
            self._screen(now, stepped)

    def _screen(self, now, stepped):
        """Draw at most every SCREEN_MS (and on every step, so the playhead is never behind), then send it.
        Sending stops the loop for a few ms, so while the beat plays it happens right after a step fires:
        the sounds have just started and the next step is as far away as it gets."""
        if stepped or now >= self._next_screen:
            self._next_screen = now + SCREEN_MS
            self._draw(now)
        if not self.display.dirty:
            return
        if not self._screen_due:
            self._screen_due = now + SCREEN_LATE_MS
        if stepped or not self.beat.playing or now >= self._screen_due:
            self.display.refresh()
            self._screen_due = 0

    def _play_beat_sounds(self, now):
        """Play the sounds of every step that is due. Returns True if a step fired."""
        if self._skip_once and not self.beat.playing:
            self._skip_once = {}
        due = self.beat.tick(now)
        for step, sounds in due:
            heard = [n for n, s in self._skip_once.items() if s == step]
            for n in heard:
                del self._skip_once[n]
            for name in sounds:
                if name not in self.controls.muted and name not in heard:
                    self.play_sound(name)
        return bool(due)

    def _report_team_code_errors(self):
        for hook, line, text in hooks.errors:
            self.link.send({"err": {"hook": hook, "line": line, "text": text}})
            print(text)
            self.screen_text("ERR L%s" % (line or "?"), 2)
        del hooks.errors[:]

    def _input(self, ev, now):
        kind = ev[0]
        if kind == "pad":
            self._pad_event(ev[1], ev[2], now)
        elif kind == "key":
            self._key_event(ev[1], ev[2], now)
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

    def _pad_event(self, n, down, now):
        self.link.event("pad", n=n, on=down)
        if down:
            for action in self.controls.pad_down(n, self.project["pads"], now):
                self._do(action, now)
            hooks.fire_pad(n)
        else:
            hooks.fire_release(n)
        self._send_pad_midi(n, down)

    def _key_event(self, name, down, now):
        self.link.event("key", name=name, on=down)
        actions = self.controls.key_down(name, now) if down else self.controls.key_up(name, now)
        for action in actions:
            self._do(action, now)
        if down:
            hooks.fire_key(name)

    def _send_pad_midi(self, n, down):
        midi = self.project["midi"]
        if midi["enabled"]:
            status = MIDI_NOTE_ON if down else MIDI_NOTE_OFF
            self.hw.midi_send(status, midi["pad_notes"][n], MIDI_VELOCITY if down else 0, midi["channel"])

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
            self._record_hit(action[1], now)
        elif op == "mode":
            self.screen_text(action[1] or "", 0.8)
        elif op == "clear_sound":
            sel = self.selected_sound()
            if sel:
                self.beat.clear_sound(sel)
                self.screen_text("CLR " + sel.upper().replace("_", " "), 1)
        elif op == "copy_pattern":
            if self.beat.copy_pattern():
                self.screen_text("COPY>PAT %d" % (self.beat.current + 1), 1)
            else:
                self.screen_text("PATS FULL", 1)
        elif op == "unmute_all":
            self.screen_text("ALL ON", 1)

    def _record_hit(self, sound, now):
        """LIVE + pad: put the hit on the nearest step. Only while the beat plays, so there is a step to land on."""
        if not self.beat.playing:
            self.screen_text("PRESS PLAY", 1)
            return
        step = self.beat.nearest_step(now)
        self.beat.set_step(sound, step, True)
        if step != self.beat.step:
            self._skip_once[sound] = step          # it was heard just now; don't play it again a moment later

    def _gesture_action(self, name, now):
        if name == "tempo_up":
            self.beat.tempo += TEMPO_NUDGE
        elif name == "tempo_down":
            self.beat.tempo -= TEMPO_NUDGE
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
            self.beat.swing = max(0.0, min(projectmod.SWING_MAX, value))
        else:
            projectmod.set_path(self.project, path, value)
            if path == "volume":
                self.hw.set_volume(value)
            elif path.startswith("fx."):
                self._apply_fx()

    def _apply_fx(self):
        echo = self.project["fx"]["echo"]
        self.hw.set_echo(mix=echo["mix"], time_ms=echo["time_ms"], feedback=echo["feedback"])
        self.hw.set_dirt(drive=self.project["fx"]["drive"], crush=self.project["fx"]["crush"])

    def _map_controls(self):
        self._map_knobs()
        self._map_tilt()
        self._map_hand_distance()

    def _map_knobs(self):
        if self.controls.locked:                           # demo lock: only pads and PLAY change anything
            return
        layer = self.controls.knob_layer()
        if layer != self._knob_layer:                      # a knob's job changed: it must move before it takes over,
            self._knob_layer = layer                       # so holding SHIFT doesn't jump a setting to the knob
            self._knob_boot = [self.hw.knob(i) for i in range(3)]
            self._knob_applied = [None, None, None]
            self._bend_base = {}
        for i, key in enumerate(KNOB_NAMES):
            raw = self.hw.knob(i)
            if self._knob_boot[i] is None:
                self._knob_boot[i] = raw                   # pickup: ignore a knob until it actually moves
                continue
            if self._knob_applied[i] is None and abs(raw - self._knob_boot[i]) < KNOB_PICKUP:
                continue
            spec = self.controls.knob_spec(i, self.project["knobs"], KNOB_NAMES)
            if "bend" in spec:
                self._bend_knob(i, key, raw, spec)
                continue
            value = mapping.knob_value(raw, spec)
            if mapping.changed_enough(self._knob_applied[i], value, spec.get("min", 0), spec.get("max", 1)):
                self._knob_applied[i] = value
                target = spec.get("target", "none")
                self._apply(target, value)
                self.link.event("knob", k=key, v=round(raw, 3))
                path = mapping.resolve(target, self.selected_sound())
                if path:
                    self.screen_text(mapping.knob_label(path, value), KNOB_SHOW_S)

    def _bend_knob(self, i, key, raw, spec):
        """SHIFT + TONE: bend the selected sound's pitch from where it was, by semitones, so it never jumps."""
        sel = self.selected_sound()
        if not sel:
            return
        semis = (raw - self._knob_boot[i]) * spec["bend"]
        if not mapping.changed_enough(self._knob_applied[i], semis, -spec["bend"], spec["bend"]):
            return
        self._knob_applied[i] = semis
        base = self._bend_base.setdefault(sel, self.project["sounds"][sel]["pitch"])
        pitch = projectmod.clamp(base * (2 ** (semis / 12.0)), 20, 12000)
        projectmod.set_path(self.project, "sounds.%s.pitch" % sel, round(pitch, 2))
        self.link.event("knob", k=key, v=round(raw, 3))
        self.screen_text(mapping.knob_label("sounds.%s.pitch" % sel, pitch, semis), KNOB_SHOW_S)

    def _map_tilt(self):
        moves = self.project["moves"]
        if moves.get("when", "shift") != "always" and not self.controls.shift:
            return
        tilt_x, tilt_y = self.hw.tilt()
        for axis, raw, spec_name in ((0, tilt_x, "tilt_x"), (1, tilt_y, "tilt_y")):
            spec = moves[spec_name]
            if spec.get("target", "none") == "none":
                continue
            self._tilt_smooth[axis] = mapping.smooth(self._tilt_smooth[axis], raw)
            base = self._pitch_before_tilt(spec["target"])
            self._apply(spec["target"], mapping.tilt_value(self._tilt_smooth[axis], spec, base))

    def _pitch_before_tilt(self, target):
        """Tilt bends pitch in semitones around where it started. Returns that start pitch, or None for other targets."""
        path = mapping.resolve(target, self.selected_sound())
        if not (path and path.endswith(".pitch")):
            return None
        sound_name = path.split(".")[1]
        return self._tilt_base.setdefault(path, self.project["sounds"][sound_name]["pitch"])

    def _map_hand_distance(self):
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
            self._beat_action(msg.get("action"))
        elif cmd == "pad":
            self.assign_pad(int(msg.get("n", -1)), msg.get("sound"))
        elif cmd == "dump":                    # the app pulls edits made on the box (STEP mode, LIVE recording)
            self.link.send({"project": self.snapshot()})
        elif cmd == "save":
            self.link.send({"saved": self.save()})
        elif cmd == "record":
            self._record_clip(msg.get("name"))
        elif "set" in msg:
            self._command_set(msg["set"], msg.get("v"))

    def _beat_action(self, action):
        if action == "play":
            self.beat.play(self.clock())
        elif action == "stop":
            self.beat.stop()

    def _command_set(self, path, value):
        if path.startswith("beat.patterns") or path in ("beat.tempo", "beat.swing", "beat.current"):
            err = self._set_beat(path, value)
        else:
            err = projectmod.set_path(self.project, path, value)
            if not err:
                self._after_set(path, value)
        self.link.send({"ack": path, "ok": err is None, "error": err})

    def _after_set(self, path, value):
        """Some settings also need the hardware told."""
        if path.startswith("fx."):
            self._apply_fx()
        elif path == "volume":
            self.hw.set_volume(value)
        elif path == "demo_lock":
            self.controls.locked = value is True

    def _record_clip(self, name):
        """Record 2 seconds from the box mic into /sounds/<name>.wav and tell the app how it went."""
        name = mic.clean_name(name)
        if name is None:
            self.link.send({"recorded": None, "ok": False, "error": "use a short name with letters, numbers and _"})
            return
        self.screen_text("RECORD", 2)
        raw = self.hw.record_samples()
        data = mic.clip_bytes(raw) if raw else None
        if data is None:
            self.link.send({"recorded": name, "ok": False, "error": "no sound came in from the box mic"})
            return
        try:
            try:
                os.mkdir(self.root + "/sounds")
            except OSError:
                pass                                   # already there
            with open("%s/sounds/%s.wav" % (self.root, name), "wb") as f:
                f.write(data)
        except OSError as e:
            self.link.send({"recorded": name, "ok": False, "error": "could not save: %s (is the USB drive showing?)" % e})
            return
        self.link.send({"recorded": name, "ok": True, "error": None})

    def _set_beat(self, path, value):
        if path == "beat.tempo":
            self.beat.tempo = value
        elif path == "beat.swing":
            self.beat.swing = max(0.0, min(projectmod.SWING_MAX, float(value)))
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
        if self._logo_until and now >= self._logo_until:
            self.display.hide_logo()
            self._logo_until = 0
        text, until = self.message
        sel = self.selected_sound() or "-"
        if now >= until:
            text = sel.upper().replace("_", " ")
        c = self.controls
        mode = c.mode or ("SHIFT" if c.shift else "LIVE" if c.live else "")
        top = "PAT %d  %d BPM %s" % (self.beat.current + 1, self.beat.tempo, MODE_LABELS.get(mode, mode))
        cells, head = self._cells(sel, now)
        self.display.show(top, text, cells, head)

    def _cells(self, sel, now):
        """The 16 cells along the bottom of the screen. Usually the selected sound's steps and the playhead;
        in MUTE the muted pads, in PATTERN the patterns that exist (this one blinks), in SOUND the selected pad blinks."""
        c = self.controls
        blink = (now // BLINK_MS) % 2 == 0
        if c.mode == "MUTE":
            return [bool(name and name in c.muted) for name in self.project["pads"]], -1
        if c.mode == "PATTERN":
            cells = [i < len(self.beat.patterns) for i in range(16)]
            cells[self.beat.current] = blink
            return cells, -1
        if c.mode == "SOUND":
            cells = [False] * 16
            cells[c.selected_pad] = blink
            return cells, -1
        steps = [self.beat.is_on(sel, s) for s in range(16)] if sel != "-" else [False] * 16
        return steps, self.beat.step if self.beat.playing else -1
