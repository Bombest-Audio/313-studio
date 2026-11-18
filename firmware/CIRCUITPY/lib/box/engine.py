# The 313 engine: loads project.json and my_box.py, then runs the main loop forever.
# Order each pass: live-link commands -> inputs (built-in behaviour, then team hooks) -> beat -> timers ->
# knob/sensor mappings -> sensor stream -> screen. CircuitPython only (hardware); logic lives in the pure modules.
# Time inside the engine is whole milliseconds (small ints), never a float: see clock.py.
import os
import random
import sys

import box
from . import api, bootanim, hooks, keymodel, mapping, mic, toast, view
from . import project as projectmod
from .controls import Controls
from .link import Link

PROJECT_PATH = "/project.json"
SENSOR_STREAM_MS = 50       # 20 Hz while the app watches
MAP_MS = 20                 # 50 Hz knob/tilt mappings
SCREEN_MS = 100
SCREEN_LATE_MS = 200     # while the beat plays, the screen waits for a step to be sent (see display.py), but never longer
SPLASH_PATH = "/splash.bin"  # the boot animation, made by tools/make_splash.py
KNOB_PICKUP = 0.03          # SHIFT + TONE bend: the knob must move this far before the bend starts
LOCKED_TOAST_MS = 2000      # a locked key says LOCKED at most this often
MIDI_NOTE_ON = 0x90
MIDI_NOTE_OFF = 0x80
MIDI_VELOCITY = 100
TEMPO_NUDGE = 5             # BPM per tempo key press
KNOB_NAMES = ("tone", "decay", "fx")
BLINK_MS = 250
FLASH_MS = 120              # a pad that fired shows solid on the map for about one step
GLITCH_MS = 60              # SAVED lands with one glitch frame
KNOB_FX_MS = 1000           # an FX turn inside a mode shows on the last line this long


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
        self.toasts = toast.Toasts()       # the big line's one message slot
        self.toasts.hold()                 # nothing is said until the boot is over
        self._now = self.clock()           # the time of this pass, for messages posted from anywhere
        self._flash = set()                # pads shown solid on the map: they fired a moment ago
        self._flash_until = 0
        self._rec_flash = (-1, 0)          # (step, until): the step a LIVE hit just landed on
        self._live_last = None             # the sound last hit with LIVE held; the strip shows it
        self._glitch_until = 0
        self._mic = False                  # recording from the box mic: the chip says MIC
        self._fx_until = 0                 # when the FX knob's line stops replacing the exit line
        self._sheet_open = False
        self._knob_boot = [None, None, None]   # SHIFT + TONE bend: where each knob was when the bend layer began
        self._knob_applied = [None, None, None]
        self._knob_caught = [False, False, False]
        self._knob_prev = [None, None, None]
        self._knob_arrow = ["", "", ""]    # "<" or ">" while a knob has not caught its setting yet
        self._knob_layer = "normal"
        self._knob_sel = 0
        self._fired = set()                # pads whose press fired on_pad, so their release fires on_release
        self._midi_on = set()              # pads whose press sent a MIDI note on, so the note off follows
        self._undo = None                  # one slot: a beat snapshot to go back to (or forward to, after an undo)
        self._undo_is_redo = False
        self._live_snap = None             # the beat before this LIVE take began
        self._live_hits = 0
        self._locked_toast_at = -LOCKED_TOAST_MS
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
        self._remember_saved()
        api.bind(self)
        for e in errors:
            self.log("project: " + e)
        self._load_hooks()
        self._boot = None                  # (started at ms, frame count, ms per frame) while the boot animation plays
        self._boot_last = None
        self._boot_ready = False
        self._boot_begin()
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

    # ---------- boot ----------
    # The boot animation is a phase of tick(), not a loop of its own: the link still answers, a late frame is
    # skipped, and any pad or key press ends it. The beat stays stopped, and on_start waits until it is over.
    def _boot_begin(self):
        info = self.display.splash_begin(self.root + SPLASH_PATH) if self.display else None
        if info is None:
            self._boot_done()
            return
        screen = self.project["screen"]
        logo = screen.get("logo")
        card = bootanim.has_card(screen["boot_text"], logo)
        if card:
            self.display.boot_card(screen["boot_text"], logo)
        self._boot = (self.clock(), info[0], info[1], card)
        self._boot_last = None
        self._boot_ready = False

    def _boot_step(self, now):
        started, count, ms, card = self._boot
        t = now - started
        if bootanim.finished(t, card):
            self._boot_end()
            return
        st = bootanim.stage(t, card, count, ms)
        last = self._boot_last
        if st == last:
            return
        self._boot_last = st
        if last is None or st[0] != last[0]:
            self.display.splash_frame(st[0])
        if st[6] and not self._boot_ready:
            self._boot_ready = True                    # the play screen goes up under the glitch: draw all of it now
            self._draw(now)
            self.display.boot_stage(st)
            self.display.force()
            return
        self.display.boot_stage(st)
        self.display.refresh()

    def _boot_end(self):
        """The boot is over, or a press skipped it: take the boot layers off and put the play screen up."""
        self._boot = None
        self.display.splash_end()
        self._draw(self.clock())
        self.display.force()
        self._boot_done()

    def _boot_done(self):
        """Messages held back during the boot go up now, then the team's on_start. Runs once, right after the boot."""
        self.toasts.release(self.clock())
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

    def _remember_saved(self):
        """What SHIFT + SOUND and SHIFT + TEMPO go back to: the project as loaded, or as last saved."""
        self._saved_sounds = projectmod.clone(self.project["sounds"])
        self._saved_tempo = (self.beat.tempo, self.beat.swing)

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
            self._remember_saved()
            self._confirm("SAVED")
            self._glitch_until = self._now + GLITCH_MS
            return True
        except OSError as e:
            self.log("save failed: %s (is the USB drive showing? then the box can't write)" % e)
            self._error("NO SAVE")
            return False

    def assign_pad(self, n, name):
        if 0 <= n < projectmod.PAD_COUNT and (name is None or name in self.project["sounds"]):
            self.project["pads"][n] = name

    def screen_text(self, text, seconds):
        """box.screen.text: team text in the big line for `seconds`. Empty text with 0 seconds is box.screen.clear()."""
        if not text and not seconds:
            self.toasts.clear(self.clock())
        else:
            self.toasts.team(str(text), seconds, self.clock())

    def _event(self, text):
        self.toasts.event(text, self._now)

    def _confirm(self, text):
        self.toasts.confirm(text, self._now)

    def _error(self, text):
        self.toasts.error(text, self._now)

    def selected_sound(self):
        return self.project["pads"][self.controls.selected_pad]

    # ---------- main loop ----------
    def run(self):
        while True:
            self.tick(self.clock())

    def tick(self, now):
        """One pass of the main loop. `now` is the time in whole ms (from clock.py)."""
        self._now = now
        for msg in self.link.poll():
            self._command(msg)
        events = self.hw.poll(now)
        if self._boot is not None:
            events = list(events)
            if not any(ev[0] in ("pad", "key") for ev in events):
                self._boot_step(now)       # nothing pressed: keep playing (hand sensors are ignored until it ends)
                return
            self._boot_end()               # a press skips the animation and is still handled below
        for ev in events:
            self._input(ev, now)
        for action in self.controls.tick(now):
            self._do(action, now)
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
            self._flash = set(n for n, name in enumerate(self.project["pads"]) if name and name in sounds)
            self._flash_until = now + int(self.beat.step_ms())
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
            self._error("ERR L%s" % (line or "?"))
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
            fires = self.controls.pad_fires()                  # asked first: pad_down uses the same state
            for action in self.controls.pad_down(n, self.project["pads"], now, len(self.beat.patterns)):
                self._do(action, now)
            if fires:
                self._fired.add(n)
                self._midi_on.add(n)
                hooks.fire_pad(n)
                self._send_pad_midi(n, True)
        else:
            if n in self._fired:                               # only presses that fired get a release
                self._fired.discard(n)
                hooks.fire_release(n)
            if n in self._midi_on:
                self._midi_on.discard(n)
                self._send_pad_midi(n, False)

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
                if now >= self._flash_until:
                    self._flash = set()
                self._flash.add(action[1])
                self._flash_until = max(self._flash_until, now + FLASH_MS)
        elif op == "transport":
            self.beat.toggle_play(now)
        elif op == "save":
            self.save()
        elif op == "toast":
            if action[1] != "HOLD TO SAVE":                # the fill bar says it
                self._event(action[1])
        elif op == "select_pattern":
            self._select_pattern(action[1])
        elif op == "new_pattern":
            snap = self.beat.snapshot()
            if self.beat.add_empty():
                self._set_undo(snap)
                self._event("NEW PAT %d" % (self.beat.current + 1))
        elif op == "toggle_step":
            self.beat.toggle(action[1], action[2])
        elif op == "mute":
            self._event(view.display_name(action[1], 7) + (" OFF" if action[2] else " ON"))
        elif op == "tempo":
            self.beat.tempo = action[1]                    # TEMPO mode's big line shows it
        elif op == "record":
            self._record_hit(action[1], now)
        elif op == "live":
            self._live_edge(action[1])
        elif op == "clear_sound":
            sel = self.selected_sound()
            if sel:
                snap = self.beat.snapshot()
                self.beat.clear_sound(sel)
                self._set_undo(snap)
                self._confirm("CLR " + view.display_name(sel, 6))
        elif op == "copy_pattern":
            snap = self.beat.snapshot()
            if self.beat.copy_pattern():
                self._set_undo(snap)
                self._confirm("COPY>PAT %d" % (self.beat.current + 1))
            else:
                self._event("PATS FULL")
        elif op == "unmute_all":
            self._event("ALL ON")
        elif op == "reset_sound":
            self._reset_sound()
        elif op == "reset_tempo":
            self.beat.tempo, self.beat.swing = self._saved_tempo
            self._rearm_knobs()
            self._confirm("RESET %d" % self.beat.tempo)
        elif op == "undo":
            self._undo_redo()
        elif op == "locked":
            self._locked_key(now)
        # "mode", "shift" and "select" change state in controls; nothing more to do. Modes never toast.

    def _locked_key(self, now):
        """A key pressed on a locked box. Say so, unless the team's own on_key is already answering it."""
        if hooks.has_key_hook() or now - self._locked_toast_at < LOCKED_TOAST_MS:
            return
        self._locked_toast_at = now
        self._confirm("LOCKED")

    def _select_pattern(self, n):
        """A pattern pad: switch now when stopped, or at the end of the bar while playing."""
        self.beat.queue(n)                                 # the header shows P1>3 while it waits for the bar to end
        if self.beat.chain:
            self._event("CHAIN ON")                    # the chain picks the pattern each bar, so the pad may not stick

    # ---------- undo: one slot that swaps, so pressing it again is redo ----------
    def _set_undo(self, snap):
        self._undo = snap
        self._undo_is_redo = False

    def _undo_redo(self):
        if self._undo is None:
            self._event("NO UNDO")
            return
        now_state = self.beat.snapshot()
        self.beat.restore(self._undo)
        self._undo = now_state
        self._confirm("REDO" if self._undo_is_redo else "UNDO")
        self._undo_is_redo = not self._undo_is_redo
        self._rearm_knobs()

    def _live_edge(self, down):
        """LIVE goes down or up. A take is one undo step: the beat as it was when LIVE went down."""
        if down:
            self._live_snap = self.beat.snapshot() if self.beat.playing else None
            self._live_hits = 0
            return
        if self._live_hits:
            self._set_undo(self._live_snap)
            self._event("+%d HITS" % self._live_hits)
        self._live_snap, self._live_hits = None, 0

    def _reset_sound(self):
        """SHIFT + SOUND: the selected sound goes back to its recipe as loaded or last saved."""
        sel = self.selected_sound()
        saved = self._saved_sounds.get(sel) if sel else None
        if saved is None:
            return
        self.project["sounds"][sel].clear()                # in place, so anything holding the recipe sees it
        self.project["sounds"][sel].update(projectmod.clone(saved))
        self._bend_base.pop(sel, None)
        for path in [p for p in self._tilt_base if p.startswith("sounds.%s." % sel)]:
            del self._tilt_base[path]
        self._rearm_knobs()
        self._confirm("RESET " + view.display_name(sel, 4))

    def _record_hit(self, sound, now):
        """LIVE + pad: put the hit on the nearest step. Only while the beat plays, so there is a step to land on."""
        self._live_last = sound                            # the strip follows the last hit while LIVE is held
        if not self.beat.playing:
            return                                         # line A says PLAY TO REC
        step = self.beat.nearest_step(now)
        self.beat.set_step(sound, step, True)
        self._live_hits += 1
        self._rec_flash = (step, now + int(self.beat.step_ms()))
        if step != self.beat.step:
            self._skip_once[sound] = step          # it was heard just now; don't play it again a moment later

    def _gesture_action(self, name, now):
        if not keymodel.allowed("gesture:" + name, self.controls.locked):
            return                                      # a locked box only starts and stops; the hooks still fired
        if name == "tempo_up":
            self.beat.tempo += TEMPO_NUDGE
            self._event("%d BPM" % self.beat.tempo)
        elif name == "tempo_down":
            self.beat.tempo -= TEMPO_NUDGE
            self._event("%d BPM" % self.beat.tempo)
        elif name == "next_pattern":
            self.beat.next_pattern()
            self._event("PAT %d" % (self.beat.current + 1))
        elif name == "prev_pattern":
            self.beat.prev_pattern()
            self._event("PAT %d" % (self.beat.current + 1))
        elif name == "randomize":
            snap = self.beat.snapshot()
            names = [n for n in self.project["pads"][:8] if n]
            self.beat.randomize(names, random.random)
            self._set_undo(snap)
            self._event("NEW BEAT")
        elif name == "clear":
            snap = self.beat.snapshot()
            self.beat.clear()
            self._set_undo(snap)
            self._event("CLEARED")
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

    def _rearm_knobs(self):
        """Every knob must catch its setting again before it changes anything. Called whenever a knob's job or the
        setting under it changes: a new layer, a new selected sound, an unlock, a reset, an undo."""
        self._knob_caught = [False, False, False]
        self._knob_prev = [None, None, None]
        self._knob_applied = [None, None, None]
        self._knob_arrow = ["", "", ""]

    def _map_knobs(self):
        c = self.controls
        if not keymodel.allowed("knob", c.locked):         # demo lock: only pads and PLAY change anything
            return
        layer = c.knob_layer()
        if layer != self._knob_layer or c.selected_pad != self._knob_sel:
            self._knob_layer, self._knob_sel = layer, c.selected_pad
            self._rearm_knobs()
            self._knob_boot = [self.hw.knob(i) for i in range(3)]
            self._bend_base = {}
        for i, key in enumerate(KNOB_NAMES):
            raw = self.hw.knob(i)
            spec = c.knob_spec(i, self.project["knobs"], KNOB_NAMES)
            if "bend" in spec:
                self._bend_knob(i, key, raw, spec)
            else:
                self._catch_knob(i, key, raw, spec)

    def _catch_knob(self, i, key, raw, spec):
        """A knob does nothing until it reaches the setting it controls (catch pickup), so touching it never jumps."""
        target = spec.get("target", "none")
        path = mapping.resolve(target, self.selected_sound())
        if not path:
            return
        prev = self._knob_prev[i]
        self._knob_prev[i] = raw
        if not self._knob_caught[i]:
            current = self._setting(path)
            if current is None:
                return
            want = mapping.inverse(current, spec, path)
            if not mapping.caught(raw, prev, want):
                self._knob_arrow[i] = "<" if raw > want else ">"        # which way to turn to catch it (on the knob's line)
                return
            self._knob_caught[i] = True
            self._knob_arrow[i] = ""
            if abs(raw - want) <= mapping.PICKUP:
                self._knob_applied[i] = mapping.knob_setting(raw, spec, path)   # resting on the setting: nothing to change
                return
        value = mapping.knob_setting(raw, spec, path)
        if mapping.changed_enough(self._knob_applied[i], value, spec.get("min", 0), spec.get("max", 1)):
            self._knob_applied[i] = value
            self._apply(target, value)
            self.controls.note_used()                                   # a held mode key becomes a hold
            self.link.event("knob", k=key, v=round(raw, 3))
            if i == 2:
                self._fx_until = self._now + KNOB_FX_MS                 # inside a mode the FX line shows for a moment

    def _setting(self, path):
        """The current value of a project path ("beat.tempo", "sounds.kick.tone_hz", "volume"...), or None."""
        if path == "beat.tempo":
            return self.beat.tempo
        if path == "beat.swing":
            return self.beat.swing
        node = self.project
        for part in path.split("."):
            if not isinstance(node, dict) or part not in node:
                return None
            node = node[part]
        return node if isinstance(node, (int, float)) else None

    def _bend_knob(self, i, key, raw, spec):
        """SHIFT + TONE: bend the selected sound's pitch from where it was, by semitones, so it never jumps."""
        sel = self.selected_sound()
        if not sel or self._knob_boot[i] is None:
            return
        if self._knob_applied[i] is None and abs(raw - self._knob_boot[i]) < KNOB_PICKUP:
            return                                      # a bend starts when the knob really moves
        semis = (raw - self._knob_boot[i]) * spec["bend"]
        if not mapping.changed_enough(self._knob_applied[i], semis, -spec["bend"], spec["bend"]):
            return
        self._knob_applied[i] = semis
        base = self._bend_base.setdefault(sel, self.project["sounds"][sel]["pitch"])
        pitch = projectmod.clamp(base * (2 ** (semis / 12.0)), 20, 12000)
        projectmod.set_path(self.project, "sounds.%s.pitch" % sel, round(pitch, 2))
        self.controls.note_used()
        self.link.event("knob", k=key, v=round(raw, 3))

    def _map_tilt(self):
        moves = self.project["moves"]
        if not keymodel.allowed("tilt", self.controls.locked):
            return
        if moves.get("when", "live") != "always" and not self.controls.live:
            return                                      # tilt moves work only while LIVE is held, unless set to always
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
        if not keymodel.allowed("hand", self.controls.locked):
            return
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
            was = self.controls.locked
            self.controls.locked = value is True
            if was and not self.controls.locked:
                self._rearm_knobs()                    # unlocked: the knobs must catch their settings again

    def _record_clip(self, name):
        """Record 2 seconds from the box mic into /sounds/<name>.wav and tell the app how it went."""
        name = mic.clean_name(name)
        if name is None:
            self.link.send({"recorded": None, "ok": False, "error": "use a short name with letters, numbers and _"})
            return
        now = self.clock()
        self._now = now
        self._mic = True
        self._confirm("RECORD 2S")
        self._draw(now)                                # the recording stops the loop for 2 s: put the screen up first
        if self.display:
            self.display.force()
        try:
            raw = self.hw.record_samples()
        finally:
            self._mic = False
        self._now = self.clock()
        data = mic.clip_bytes(raw) if raw else None
        if data is None:
            self._error("NO SOUND")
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
            self._error("NO SAVE")
            self.link.send({"recorded": name, "ok": False, "error": "could not save: %s (is the USB drive showing?)" % e})
            return
        self._confirm("GOT CLIP")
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
    def _knob_lines(self):
        """The three knob lines for what the knobs do right now: (label, value, arrow) each, or () for none."""
        c = self.controls
        layer = c.knob_layer()
        out = []
        for i in range(3):
            spec = c.knob_spec(i, self.project["knobs"], KNOB_NAMES)
            if "bend" in spec:
                semis = self._knob_applied[i] if self._knob_applied[i] is not None else 0
                out.append(("PITCH", "%+d" % round(semis), ""))
                continue
            path = mapping.resolve(spec.get("target", "none"), self.selected_sound())
            current = self._setting(path) if path else None
            if current is None:
                out.append(())
                continue
            label, value = mapping.knob_parts(path, current)
            arrow = self._knob_arrow[i] if not self._knob_caught[i] and layer is not None else ""
            out.append((label, value, arrow))
        return out

    def _view_state(self, now):
        """Everything the screen depends on, as the plain dict view.build() reads."""
        c = self.controls
        beat = self.beat
        sel = self.selected_sound()
        mode = c.mode
        shown = self._live_last if (c.live and self._live_last) else sel
        steps = [beat.is_on(shown, s) for s in range(16)] if shown else [False] * 16
        flash_step, flash_until = self._rec_flash
        pads = self.project["pads"]
        resting = toast.resting(mode, sel, beat.current + 1, beat.tempo, self.project["screen"]["play_view"],
                                self.toasts.last_team_text)
        if mode is None and not c.locked and self.project["screen"]["play_view"] == "bpm":
            resting = "%d BPM" % beat.tempo
        queued = beat.queued
        return {
            "pads": pads, "sel": c.selected_pad, "muted": c.muted, "mode": mode, "held": c.km.held is not None,
            "shift": c.shift, "live": c.live, "locked": c.locked, "mic": self._mic, "playing": beat.playing,
            "step": beat.step, "head": beat.step, "pattern": beat.current + 1,
            "queued": None if queued is None else queued + 1, "pattern_count": len(beat.patterns),
            "tempo": beat.tempo, "steps": steps, "sel_muted": bool(sel and sel in c.muted),
            "fired": self._flash if now < self._flash_until else (), "flash": flash_step if now < flash_until else -1,
            "blink": (now // BLINK_MS) % 2 == 0, "beat_count": self._beat_count(), "knobs": self._knob_lines(),
            "show_fx": now < self._fx_until, "hook_paused": bool(hooks.paused()),
            "toast": self.toasts.current(now), "resting": resting, "save_bar": c.save_progress(now),
            "glitch": now < self._glitch_until, "sheet": c.sheet_visible(now),
        }

    def _beat_count(self):
        """TEMPO mode's bottom row: the quarter note playing, or the taps counted so far."""
        if self.beat.playing:
            return max(0, self.beat.step) // 4 + 1
        return min(4, self.controls.tap_count())

    def _draw(self, now):
        self.display.show(view.build(self._view_state(now)))

