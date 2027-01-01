# The 313 engine: loads project.json and my_box.py, then runs the main loop forever.
# Order each pass: live-link commands -> inputs (built-in behaviour, then team hooks) -> beat -> timers ->
# knob/sensor mappings -> sensor stream -> screen. CircuitPython only (hardware); logic lives in the pure modules.
# Time inside the engine is whole milliseconds (small ints), never a float: see clock.py.
import gc
import random
import sys

import box
from . import api, audiobudget, bootanim, fxsend, hooks, keymodel, mic, toast, validate, view
from . import kit as kitmod
from . import notes as notesmod
from . import project as projectmod
from .controls import Controls, KNOB_NAMES
from .gcplan import GcPlan
from .knobcc import KnobCC
from .midiout import MidiOut, NOTE_ON as MIDI_NOTE_ON, NOTE_OFF as MIDI_NOTE_OFF, CC as MIDI_CC
from .pickup import KnobPickup
from .link import Link
from .moves import Moves
from .roll import Roll
from .sequencer import LATE_STEPS
from .settings import Settings
from .softshoulders import SoftShoulders
from .undo import Undo

PROJECT_PATH = "/project.json"
SENSOR_STREAM_MS = 50       # 20 Hz while the app watches
MAP_MS = 20                 # 50 Hz knob/tilt mappings
SCREEN_MS = 100
SCREEN_GAP_MS = 3        # leave this much time before the next step after a screen send
SCREEN_PREP_MS = 40      # drawing and planning each reached 16 ms on box 313-001 under a busy synth beat
WAVE_WORK_MS = 50         # a queued wavetable pass can take about 40 ms on the box
# Garbage collection: CircuitPython collects when its heap runs out, wherever the loop is: about 15 ms on the box
# (measured with tools/bench_screen.py). While the beat plays, collect a little early, in a gap between steps.
# gcplan.py decides when: it learns from gc.mem_alloc() where CircuitPython collects by itself, because gc.mem_free()
# also counts RAM the collector has not been given yet and can stay high right up to a collection. Each reading walks
# the heap table (up to 29 ms under synth load on box 313-001), so gcplan.py also says when a look is worth it.
GC_MS = 16
GC_READ_MS = 32          # heap readings reached 29 ms on box 313-001 during the busy synth stress
GC_FREE_BELOW = 48000    # free-memory fallback while there is no usable ceiling
GC_CHECK_MS = 50         # the shortest wait between looks at the heap (gcplan.py decides when a look is worth it)
                         # 100 ms was too slow: with a long list CircuitPython got there first 69 times in 5 min
_mem_free = getattr(gc, "mem_free", None)   # CircuitPython only; CPython has no mem_free, so there is nothing to do
_mem_alloc = getattr(gc, "mem_alloc", None)
_gc_collect = gc.collect
SCREEN_MIRROR_MS = 200   # the app's copy of the screen: at most 5 sends a second (docs/live-link.md)
SPLASH_PATH = "/splash.bin"  # the boot animation, made by tools/make_splash.py
SHOULDERS_PATH = "/shoulders"  # there if this box has real SHIFT/LIVE switches: the face-key chords stay off
LOCKED_TOAST_MS = 2000      # a locked key says LOCKED at most this often
MIDI_VELOCITY = 100
TEMPO_NUDGE = 5             # BPM per tempo gesture
RANDOM_PADS = 8             # a "randomize" gesture uses the sounds on the first pads
BLINK_MS = 250
NO_STEPS = (False,) * 16        # the strip of a pad with no sound, or a sound with no row in this pattern. Never changed.
FLASH_MS = 120              # a pad that fired shows solid on the map for about one step
GLITCH_MS = 60              # SAVED lands with one glitch frame
KNOB_SHOW_MS = 1000         # a knob turn takes over the screen until this long after the last move
HOLD_VOICES = 12            # held notes (hold sounds) at once, all sounds together, counting the ones still fading
                            # after a let-go: past it the oldest end fast, so drums always find a free channel of the 24
HOLD_SAFETY_MS = 10000      # a held note lets go by itself after this long, so a lost pad-up can't leave a drone
POLY_NOTES = 4              # notes of one sound ringing at once when code plays it at different notes (a chord)
INPUT_KINDS = ("pad", "key")  # a press of one of these ends the boot early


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
        self.kit, kit_error = self._load_kit_index()   # before the project: kit drum names are checked against it
        self.kit_tables = {}               # kit table name -> array('h'), only the ones the project's sounds play
        self._cuts = []                    # [ms, notes]: kit hits shortened by decay_ms, let go when the time comes
        self._held = []                    # [key, sound, (notes, echo notes), release_ms, let go at ms]: hold sounds,
                                           # oldest first. key is ("pad", n), or ("code", sound, Hz)
        self._tails = []                   # [(gone at ms, (notes, echo notes))]: held notes fading after a let-go.
                                           # They keep their synthio channels until then, so they count too
        self.project, errors = self._load_project()
        self._load_kit_pool()                  # now, while the heap still has big free stretches (kit.load_pool)
        self.beat = box.beat
        self.beat.load(self.project["beat"])
        self.beat.stop()                   # a restart always begins stopped (matters on a computer, where box.beat lives on)
        self.beat.on_change = self._beat_changed
        self.beat.known = self._sound_names
        self.controls = Controls()
        self.soft_shoulders = SoftShoulders(self._has_shoulders(), self._shoulders_fitted)
        self.controls.locked = self.project["demo_lock"]
        self._send_failed = False          # the last effect send copy could not be made (logged once, not per hit)
        self.playing_notes = {}            # sound name -> (notes, its echo copy's notes), so a re-hit or choke releases cleanly
        self._poly = {}                    # sound name -> [(Hz, (notes, echo notes))]: its hits still ringing, oldest first
        self._last_note = {}               # sound name -> (Hz, ms it rings until): where a gliding sound glides from
        self._hook_pad = None              # the pad whose on_pad hooks are running: hold notes they play are that pad's
        self.toasts = toast.Toasts()       # the takeover's one message slot, and the note line
        self.toasts.hold()                 # nothing is said until the boot is over
        self._now = self.clock()           # the time of this pass, for messages posted from anywhere
        self._flash = set()                # pads shown solid on the map: they fired a moment ago
        self._flash_until = 0
        self._steps_row, self._steps = None, NO_STEPS    # the last row drawn for the strip, and its steps (see _steps_of)
        self._glitch_until = 0
        self._mic = False                  # recording from the box mic: the chip says MIC
        self._knob_seen = (-1, -KNOB_SHOW_MS)   # (knob, ms): the knob that moved last, for the knob takeover
        self._hits_rows = None             # the current pattern's rows when row_hits was last worked out
        self._hits = NO_STEPS              # steps where any sound in the current pattern plays
        self._fired = set()                # pads whose press fired on_pad, so their release fires on_release
        self._midi_on = {}                 # pad -> (note, channel, wipes) its press sent, so the matching note off follows
        self.undo = Undo(self.beat)
        self._live_snap = None             # the beat before this LIVE take began
        self._live_hits = 0
        self._input_at = 0                 # when the input being handled really happened (see _input)
        self._steps_left = LATE_STEPS      # how many more steps this pass of the loop may play
        self.roll = Roll()                 # pads held down with LIVE: they repeat on every step
        self._locked_toast_at = -LOCKED_TOAST_MS
        self._skip_once = {}               # LIVE: sound -> (step, pattern) it was just recorded on (already heard)
        self._next_map = 0
        self._next_stream = 0
        self._next_screen = 0
        self._gc_ms = GC_MS                # how long a collection takes here: measured as the box runs
        self._gc_warned = False
        self._gc_plan = GcPlan(GC_FREE_BELOW, GC_CHECK_MS)
        self._gc_reads = 0                 # looks at the heap (each one stops the box for a few ms)
        self._gc_due = False               # a collection is due: waiting for a gap, no need to look again
        self._mirrored = None              # the last View sent to the app, or None if it has none
        self._next_mirror = 0
        self._last_step_sent = -1
        if hardware is None:
            from .hw import Hardware
            hardware = Hardware(self.log)
        self.hw = hardware
        self.display = display             # the simulator passes its own; on the box this is built from the I2C bus
        if display is None and self.hw.i2c:
            from .display import Display
            self.display = Display(self.hw.i2c, self.log)
        # after the screen, so the screen never goes short of memory for it
        self._notes_for, self._cut_ms, self._use_kit, self._fade, self._prepare, self._cut, self._work = \
            self._load_sound()
        self.settings = Settings(self.project, self.beat, self.hw, self.selected_sound)
        self.settings.kit = self._kit_voices()
        self._kit_said = False             # the box said once that the kit could not be used
        if kit_error and (kit_error[1] or kitmod.drums_in(self.project["sounds"])):
            self._kit_trouble(kit_error[0])
        self._load_kit_tables(True)
        self.knobs = KnobPickup(self.controls, self.settings, self.hw.knob, self._knob_turned)
        self.moves = Moves(self.controls, self.settings, self.hw)
        self.knob_cc = KnobCC()
        # the write is looked up on every call, so hardware that is swapped out (tests do this) is still the one used
        self.midi_out = MidiOut(lambda status, a, b, channel: self.hw.midi_send(status, a, b, channel), self.log)
        self._actions = self._action_table()
        self._gestures = self._gesture_table()
        self._commands = self._command_table()
        self.hw.set_volume(self.project["volume"])
        self.settings.apply_fx()
        self._remember_saved()
        try:
            mic.recover_clips(self.root)
        except OSError as error:
            self.log("could not recover recordings: %s" % error)
        api.bind(self)
        for e in errors:
            self.log("project: " + e)
        self._load_hooks()
        self.boot = bootanim.Player(self.display)
        screen = self.project["screen"]
        if not self.boot.begin(self.root + SPLASH_PATH, screen["boot_text"], screen.get("logo"), self.clock()):
            self._boot_done()
        self.send_hello()

    # ---------- setup ----------
    def _has_shoulders(self):
        try:
            with open(self.root + SHOULDERS_PATH) as f:
                f.read(1)
            return True
        except OSError:
            return False

    def _shoulders_fitted(self):
        """The first real SHIFT or LIVE press: remember it, so the chords stay off after a restart. Called once.
        A few bytes, so the main loop barely notices. A read-only drive (recovery mode) only means the box learns
        again next time."""
        try:
            with open(self.root + SHOULDERS_PATH, "w") as f:
                f.write("fitted\n")
            self.log("shoulder switches found: the SHIFT and LIVE chords are off on this box")
        except OSError as e:
            self.log("shoulder switches found, but could not remember it: %s" % e)

    def _load_project(self):
        try:
            with open(self.root + PROJECT_PATH) as f:
                return projectmod.load(f.read(), self._kit_voices())
        except OSError:
            return projectmod.default_project(), ["no project.json on the box; using the fallback"]

    def _load_sound(self):
        """Load the synth voices now. sound.py builds its wave tables when it loads, about half a second on the box,
        and a first hit must not wait for that. If it can't load (no memory left for the tables), the box still
        starts: synth sounds stay silent and recorded clips play. Returns sound.py's (notes_for, cut_ms, use_kit,
        fade, prepare, cut, work), or seven Nones."""
        try:
            from .sound import notes_for, cut_ms, use_kit, fade, prepare, cut, work
            return notes_for, cut_ms, use_kit, fade, prepare, cut, work
        except (ImportError, MemoryError) as e:
            self.log("synth sounds are off: the sound module did not load (%s). Recorded clips still play." % e)
            return None, None, None, None, None, None, None

    # ---------- the drum kit (sounds/kit, kit.py) ----------
    def _load_kit_index(self):
        """Read kit.json. Returns (index or None, None or (why, broken)): broken is True when the file is there but
        cannot be used, so the box says so even if no sound plays a kit drum yet."""
        try:
            with open(self.root + kitmod.INDEX) as f:
                text = f.read()
            return kitmod.parse(text), None
        except OSError:
            return None, ("there is no readable kit.json in /sounds/kit", False)
        except Exception as e:             # KitError, MemoryError, or a shape parse() did not expect: never stop the box
            return None, (str(e), True)

    def _kit_voices(self):
        return self.kit["voices"] if self.kit else None

    def _kit_trouble(self, why):
        """Say once that kit drums play a short blip instead. The box keeps playing."""
        if not self._kit_said:
            self._kit_said = True
            self.log("kit drums play a short blip instead: %s. Tell a mentor." % why)

    def _load_kit_pool(self):
        """Read every table the project's kit drums play into one block, before the hardware and screen are set up.
        A failure here is not said yet: _load_kit_tables tries again table by table and says why if that fails too."""
        if not self.kit:
            return None
        try:
            kitmod.load_pool(self.kit, self.root + kitmod.DIR,
                             kitmod.tables_for(self.kit, kitmod.drums_in(self.project["sounds"])), self.kit_tables)
        except (kitmod.KitError, OSError, MemoryError) as e:
            self.kit_tables = {}
            return str(e)
        return None

    def _load_kit_tables(self, now=False):
        """Read the tables the project's kit drums play and are not loaded yet, then hand the kit to sound.py.
        Runs at project load and after the app changes a sound, never when a pad is hit. A table that will not load
        leaves its drums on the blip; the rest of the box carries on."""
        if self._use_kit is None:
            return
        if self.kit:
            want = kitmod.tables_for(self.kit, kitmod.drums_in(self.project["sounds"]))
            if not want <= set(self.kit_tables):
                try:
                    kitmod.load_tables(self.kit, self.root + kitmod.DIR, want, self.kit_tables)
                except (kitmod.KitError, OSError, MemoryError) as e:
                    self._kit_trouble("a kit table did not load (%s)" % e)
        self._use_kit(self.kit, self.kit_tables)
        # the saw, square and pulse bands the sounds play: built at once at project load, else a little each pass
        self._prepare(self.project["sounds"], now)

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
    # The boot animation (bootanim.Player) is a phase of tick(), not a loop of its own: the link still answers, a late
    # frame is skipped, and any pad or key press ends it. The beat stays stopped, and on_start waits until it is over.
    def _boot_end(self):
        """The boot is over, or a press skipped it: take the boot layers off and put the play screen up."""
        self.boot.end()
        self._draw(self.clock())
        self.display.force()
        self._boot_done()

    def _boot_done(self):
        """Messages held back during the boot go up now, then the team's on_start. Runs once, right after the boot.
        The box's serial number is the least important: it shows only if nothing else does."""
        self.knobs.follow_volume_at_boot()
        now = self.clock()
        self.toasts.release(now)
        if self.hw.serial:
            self.toasts.event(self.hw.serial, now)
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
                                  "addons": list(self.hw.addons), "sensors": self.hw.built_in_sensors(),
                                  "serial": self.hw.serial}})

    # ---------- called by the box API (api.py) ----------
    def set_sound(self, name, key, value):
        """box.sounds[name].<setting> = value, from team code. api.py has checked it is a number. A number out of
        range is pulled into range, not refused: a sum made from a knob or a tilt overshoots all the time."""
        lo, hi = projectmod.sound_range(key)
        sound = self.project["sounds"][name]
        old = sound[key]
        sound[key] = projectmod.clamp(value, lo, hi)
        if key == "pitch":
            sound["note"] = None                               # a pitch in Hz replaces the note name
            if notesmod.band(old) != notesmod.band(sound[key]):
                self.sounds_changed()                          # code may set a pitch often: only on a new band

    def sounds_changed(self):
        """A sound's wave, pitch or recipe changed outside a load: get its band tables ready now, not on the next
        hit (sound.prepare)."""
        if self._prepare:
            self._prepare(self.project["sounds"], False)          # queued: work() builds it a little each pass

    def set_note(self, name, value):
        """box.sounds[name].note = "C3" (or None, which keeps the pitch). Raises ValueError for a name it can't read."""
        sound = self.project["sounds"][name]
        if value is None:
            sound["note"] = None
            return
        if not isinstance(value, str):
            raise ValueError(notesmod.note_error(value))
        sound["pitch"] = notesmod.hz(value)
        sound["note"] = notesmod.name(value)
        self.sounds_changed()

    def tweak_sound(self, name, moves):
        """box.sounds[name].tweak(bright=1, ...): moves on the sound as it is now. Raises ValueError on a bad move."""
        errors = []
        checked = notesmod.check_moves(moves, errors, "tweak")
        if errors:
            raise ValueError(errors[0])
        notesmod.apply_moves(self.project["sounds"][name], checked)
        self.sounds_changed()

    def make_sound(self, name, like, note=None, moves=None):
        """box.sounds.make: create or replace sound name from a preset. Only the recipe: pads stay as they are.
        Raises ValueError with a message a student can act on."""
        if not isinstance(name, str) or not 0 < len(name) <= 16:
            raise ValueError("a sound name is text of 1 to 16 letters, like \"bass\". It got %r." % (name,))
        err = projectmod.preset_error(like, "like")
        if err:
            raise ValueError(err)
        raw = {"like": like}
        if note is not None:
            raw["note"] = note
        if moves:
            raw["moves"] = moves
        errors = []
        made = projectmod.normalize_sound(raw, name, errors, self._kit_voices())
        if errors:
            raise ValueError(errors[0].split(name + ".", 1)[-1])
        sound = self.project["sounds"].setdefault(name, {})
        sound.clear()                                          # in place, so anything holding the recipe sees it
        sound.update(made)
        self._load_kit_tables()

    def play_sound(self, name, pitch=None):
        """Play a sound once. pitch (Hz) plays it at that pitch without changing the project. A hold sound played
        this way (the beat, code, the app) lets go after its decay_ms: only a pad holds it (hold_pad)."""
        if self.beat.playing and self._steps_left:
            now = self.clock()
            if self.beat.pending(now):
                self._play_beat_sounds(now)                  # a second manual hit must not put a due step behind it
        recipe = self.project["sounds"].get(name)
        if recipe is None:
            return
        if recipe["wave"] == "clip" and recipe.get("clip"):
            self.hw.play_clip(self.root + "/sounds/" + recipe["clip"])
            return
        if self._notes_for is None:
            return                                             # the synth voices did not load (see _load_sound)
        if pitch is not None:
            recipe = dict(recipe)
            recipe["pitch"] = projectmod.clamp(pitch, *projectmod.sound_range("pitch"))
        if self._holds(recipe):
            if self._hook_pad is not None:                     # played by an on_pad hook: it holds while that pad does
                self._hold(("pad", self._hook_pad, name, recipe["pitch"]), name, recipe, HOLD_SAFETY_MS)
            else:
                self._hold(("code", name, recipe["pitch"]), name, recipe, min(recipe["decay_ms"], HOLD_SAFETY_MS))
            return
        ringing = self._poly.setdefault(name, [])
        if pitch is None or recipe.get("glide_ms") or recipe["wave"] in ("kit", "noise"):
            self._release_sound(name)                          # a re-hit cuts the last hit of the same sound
            ringing = self._poly.setdefault(name, [])
        else:                                                  # code playing other notes: they ring together
            for e in [e for e in ringing if e[0] == recipe["pitch"]]:
                ringing.remove(e)
                self._release(e[1])
            while len(ringing) >= POLY_NOTES:
                self._release(ringing.pop(0)[1])
        self._choke(name, recipe)
        args = self._voice_args(name, recipe)
        notes = self._notes_for(recipe, self.hw.synth, **args)
        self.playing_notes[name] = (notes, None)               # tracked before anything else can go wrong
        ringing.append((recipe["pitch"], self.playing_notes[name]))
        self.hw.play_notes(notes)
        echo_notes = self._play_send(recipe, args)
        if echo_notes:
            self.playing_notes[name] = (notes, echo_notes)
            ringing[-1] = (recipe["pitch"], self.playing_notes[name])
        self._last_note[name] = (recipe["pitch"], self._now + int(recipe["decay_ms"]))
        cut = self._cut_ms(recipe)
        if cut is not None:                                    # a kit drum shortened by its decay: let go on time
            self._cuts.append((self._now + cut, self.playing_notes[name]))

    def _voice_args(self, name, recipe):
        """What notes_for needs beyond the recipe: the beat's step (a wobble in time) and, for a gliding sound whose
        last note still rings, where to glide from."""
        out = {"step_ms": self.beat.step_ms()}
        if recipe.get("glide_ms"):
            last = self._last_note.get(name)
            if last and last[1] > self._now:
                out["glide_from"] = last[0]
        return out

    def _release_sound(self, name):
        """Let go of every hit of this sound still ringing (and its last hit, if that was held)."""
        playing = self.playing_notes.get(name)
        ringing = self._poly.pop(name, ())
        for e in ringing:
            self._release(e[1])
        if playing and all(e[1] is not playing for e in ringing):
            self._release(playing)

    def _choke(self, name, recipe):
        """Cut the other sounds in this sound's choke group (held ones too)."""
        group = recipe.get("choke")
        if not group:
            return
        sounds = self.project["sounds"]
        for other in list(self.playing_notes):
            if other != name and sounds.get(other, {}).get("choke") == group:
                self._release_sound(other)
        for e in [e for e in self._held if e[1] != name and sounds.get(e[1], {}).get("choke") == group]:
            self._held.remove(e)
            self._cut_now(e[2])                                # a held note's own release is slow: a choke is fast

    @staticmethod
    def _holds(recipe):
        return recipe.get("hold") is True and recipe["wave"] not in ("kit", "clip")

    def hold_pad(self, n, name):
        """A pad plays a hold sound: it sounds until the pad comes up (_pad_event), or HOLD_SAFETY_MS at most."""
        recipe = self.project["sounds"].get(name)
        if recipe is None or self._notes_for is None:
            return
        self._hold(("pad", n), name, recipe, HOLD_SAFETY_MS)

    def _hold(self, key, name, recipe, ms):
        self.let_go(key)                                       # a re-hit of the same pad (or note) lets the last go
        self._choke(name, recipe)
        if recipe.get("glide_ms"):                             # a gliding sound plays one note at a time: the last
            for e in [e for e in self._held if e[1] == name]:  # ends fast, and the new one slides from its pitch
                self._held.remove(e)
                self._cut_now(e[2])
        args = self._voice_args(name, recipe)
        notes = self._notes_for(recipe, self.hw.synth, **args)
        self._make_hold_room(len(notes))
        entry = [key, name, (notes, None), recipe.get("release_ms", 150), self._now + int(ms)]
        self._last_note[name] = (recipe["pitch"], self._now + int(ms))
        self._held.append(entry)                               # tracked before anything else can go wrong
        self.playing_notes[name] = entry[2]
        self.hw.play_notes(notes)
        echo_notes = self._play_send(recipe, args)
        if echo_notes:
            entry[2] = self.playing_notes[name] = (notes, echo_notes)

    def _make_hold_room(self, count):
        """Make room for count more held voices: the oldest fading notes end fast, then the oldest held ones."""
        used = sum(len(t[1][0]) for t in self._tails) + sum(len(e[2][0]) for e in self._held)
        while used + count > HOLD_VOICES and (self._tails or self._held):
            if self._tails:
                playing = self._tails.pop(0)[1]
            else:
                e = self._held.pop(0)
                playing = e[2]
            used -= len(playing[0])
            self._cut_now(playing)

    def _cut_now(self, playing):
        """End notes in 20 ms (sound.cut), whether held, fading or not yet let go."""
        notes, echo_notes = playing
        self._cut(notes)
        if echo_notes:
            self._cut(echo_notes)
        self._release(playing)

    def let_go(self, key):
        """Let go of the held notes started under key (("pad", n) when a pad comes up), with their release fade."""
        for e in [e for e in self._held if e[0] == key]:
            self._let_go_entry(e)

    def let_go_pad(self, n):
        """Pad n came up: its hold sound and every hold note its on_pad hooks played fade out."""
        for e in [e for e in self._held if e[0][0] == "pad" and e[0][1] == n]:
            self._let_go_entry(e)

    def stop_sound(self, name):
        """box.sounds[name].stop(): every held note of this sound fades out, and a hit or a recording still ringing stops."""
        recipe = self.project["sounds"].get(name)
        if recipe and recipe["wave"] == "clip" and recipe.get("clip"):
            self.hw.stop_clip(self.root + "/sounds/" + recipe["clip"])
        for e in [e for e in self._held if e[1] == name]:
            self._let_go_entry(e)
        self._release_sound(name)
        self.playing_notes.pop(name, None)

    def _let_go_entry(self, e):
        if e in self._held:
            self._held.remove(e)
        notes, echo_notes = e[2]
        tail = self._fade(notes, e[3])
        last = self._last_note.get(e[1])
        if last:
            self._last_note[e[1]] = (last[0], min(last[1], self._now + e[3]))
        if echo_notes:
            self._fade(echo_notes, e[3])
        self._release(e[2])
        self._tails.append((self._now + tail, e[2]))           # still on its channels until the fade ends

    def _release_cuts(self, now):
        """Let go of the kit hits whose decay_ms has run out (play_sound), and of held notes whose time is up.
        Part of each pass, so nothing waits."""
        if self._held:
            for e in [e for e in self._held if e[4] <= now]:
                self._let_go_entry(e)
        if self._tails and self._tails[0][0] <= now:
            self._tails = [t for t in self._tails if t[0] > now]
        if not self._cuts:
            return
        keep = []
        for cut in self._cuts:
            if cut[0] <= now:
                self._release(cut[1])
            else:
                keep.append(cut)
        self._cuts = keep

    def _play_send(self, recipe, args=None):
        """The effect send: play a quieter copy of the sound into the echo path, if the box has one (hw.send_synth)
        and the sound has a send. Returns the copy's notes, or None. The copy is an extra: if it can't be made on
        this hit (no memory left for its notes), the sound itself has already played, the box says so once, and
        the loop goes on."""
        if not self.hw.send_synth:
            return None
        try:
            copy = fxsend.recipe(recipe)
            if not copy:
                return None
            echo_notes = self._notes_for(copy, self.hw.send_synth, **(args or {}))
            self.hw.play_send(echo_notes)
            self._send_failed = False
            return echo_notes
        except Exception as e:  # noqa: BLE001 (hardware, memory)
            if not self._send_failed:
                self._send_failed = True
                self.log("the effect send missed a hit (%s); the sound itself still plays" % e)
            return None

    def _release(self, playing):
        """Let go of a sound that is playing: its own notes, and its copy in the echo if it has one."""
        if not playing:
            return
        notes, echo_notes = playing
        self.hw.release_notes(notes)
        if echo_notes:
            self.hw.release_send(echo_notes)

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
        try:
            projectmod.write_file(self.root + PROJECT_PATH, self.snapshot())
        except OSError as e:
            self.log("save failed: %s (is the USB drive showing? then the box can't write)" % e)
            self._error("NO SAVE")
            return False
        self._remember_saved()
        self._confirm("SAVED")
        self._glitch_until = self._now + GLITCH_MS
        return True

    def assign_pad(self, n, name):
        """Put a sound on a pad (name None empties it). Returns False, and changes nothing, if n is not a pad
        number or name is not one of this project's sounds."""
        if not validate.is_index(n) or not 0 <= n < projectmod.PAD_COUNT:
            return False
        if name is not None and not (isinstance(name, str) and name in self.project["sounds"]):
            return False
        self.project["pads"][int(n)] = name
        return True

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
        self._knob_seen = (-1, -KNOB_SHOW_MS)         # an error replaces a knob takeover, and the knob does not come back

    def _note(self, text):
        """A reply to a pad tap inside a mode, in the note line under the label (docs/box-ux.md B6)."""
        self.toasts.note(text, self._now)

    def selected_sound(self):
        return self.project["pads"][self.controls.selected_pad]

    # ---------- main loop ----------
    def run(self):
        while True:
            self.tick(self.clock())

    def tick(self, now):
        """One pass of the main loop. `now` is the time in whole ms (from clock.py).
        Things are handled in the order they happened, which matters when the loop is late: pad and key events
        carry the time they happened, steps have the time they were meant to play, and a command from the app has
        just arrived, so it comes after both."""
        self._now = now
        self._steps_left = LATE_STEPS      # one pass plays at most this many steps, however it gets to them
        fired = 0
        events = self._in_time_order(self.hw.poll(now), now)   # first, while `now` is fresh: it dates each event
        events = self.soft_shoulders.feed(events, now, self.controls.locked)
        commands = self.link.poll()
        if self.boot.playing:
            self._run_commands(commands)   # the link still answers during the boot (the beat is stopped)
            commands = ()
            events = list(events)
            if not any(ev[0] in INPUT_KINDS for ev in events):
                if self.boot.step(now, self._draw):    # nothing pressed: keep playing (hand sensors wait until it ends)
                    self._boot_end()
                return
            self._boot_end()               # a press skips the animation and is still handled below
        for ev in events:
            # If the loop is late, the steps that came due before this event go first: a roll hit from before LIVE
            # came up is then in the take that LIVE closes, and an undo right after removes it too.
            at = ev[3] if len(ev) > 3 else now
            if self.beat.playing and self._steps_left:
                fired += self._play_beat_sounds(at)
            self._input(ev, now)
        now = self._now = self.clock()     # a hook can take seconds (it recorded something): go on with the real time
        if self._steps_left:
            fired += self._play_beat_sounds(now)
        else:
            # The pass used its steps on the way here. Any step still overdue is dropped, not left for the next
            # pass, where it would come after inputs that happened later (a LIVE release, an undo). A beat that was
            # only just started is not overdue, so its first step still plays on the next pass.
            self.beat.drop_late(now)
        stepped = fired > 0
        for action in self.controls.tick(now):         # timed jobs (the SHIFT + PLAY save) come after the steps due,
            self._do(action, now)                      # so a save includes them
        if commands:                       # after the steps that were already due: a save or a stop includes them
            self._run_commands(commands)
            now = self._now = self.clock()     # a command can take seconds (the mic record): go on with the real time
        hooks.run_timers(now, self.clock)
        now = self._now = self.clock()     # so can a timer
        if now >= self._next_map:
            self._next_map = now + MAP_MS
            self.knobs.update()
            self.moves.update()
            self._send_knob_midi()
            self.midi_out.retry(now)
        if self.link.watching and now >= self._next_stream:
            self._next_stream = now + SENSOR_STREAM_MS
            self._stream()
        self._report_team_code_errors()
        self._release_cuts(now)
        if self._work and (not self.beat.playing or self._room_before_step(self.clock(), WAVE_WORK_MS)):
            self._work()                       # a little of a saw, square or pulse table a sound now needs
        if self.display:
            self._screen(now, stepped)
        self._collect_in_gap()

    def _collect_in_gap(self):
        """While the beat plays and the heap is getting full, collect garbage now if it ends before the next step,
        rather than letting CircuitPython do it when the heap runs out, which may be just before a step or a pad.
        Heap readings can take 29 ms under synth load, so both gcplan.py and the beat gap decide when to look."""
        if _mem_free is None or not self.beat.playing:
            return
        if not self._gc_due:
            now = self.clock()
            if now < self._gc_plan.next_read:
                return
            if not self._room_before_step(now, GC_READ_MS):
                return
            self._gc_reads += 1
            used = _mem_alloc() if _mem_alloc else None
            # mem_free() walks the heap table too. Use it until there is a usable ceiling.
            free = _mem_free() if used is None or not self._gc_plan.has_ceiling else None
            self._gc_due = self._gc_plan.due(used, free, now)
            if not self._gc_due:
                return
        now = self.clock()                     # a reading takes a few ms: judge the gap from now
        due = self.beat.next_at
        if due is not None and due - now >= self._gc_ms + SCREEN_GAP_MS:
            self._timed_collect()

    def _timed_collect(self):
        """Collect garbage and see how long it took. A collection is normally about 14 ms, but it can take twice
        as long when the box keeps more in memory (audiobudget.py). The sound drops out if a collection outlasts
        one block of sound, so the first time one does, say so: the mixer buffer in hw.py is then too small for
        this project."""
        start = self.clock()
        _gc_collect()
        took = self.clock() - start
        self._gc_due = False
        self._gc_plan.collected(self.clock())   # the next look sees what it left; reading now would cost 4.4 ms here
        self._gc_ms = max(GC_MS, took + 2)     # the gap a collection needs before the next step
        if not self._gc_warned and not audiobudget.fits(took, self.hw.mixer_bytes):
            self._gc_warned = True
            self.log("memory cleanup took %d ms, longer than one block of sound (%d ms): the sound may click. "
                     "Tell a mentor." % (took, audiobudget.block_ms(self.hw.mixer_bytes)))

    @staticmethod
    def _in_time_order(events, now):
        """The hardware hands over pad events before key events, whatever order they happened in. Each one says when
        it happened (hw.poll), so put them back in that order: LIVE let go before a pad must be handled first."""
        if len(events) < 2:
            return events
        return sorted(events, key=lambda ev: ev[3] if len(ev) > 3 else now)

    def _screen(self, now, stepped):
        """Draw periodically and on each step. Leave room for preparation as well as the screen send."""
        if self.beat.playing and not self._room_before_step(self.clock(), SCREEN_PREP_MS):
            return
        if stepped or now >= self._next_screen:
            self._next_screen = now + SCREEN_MS
            self._draw(now, stepped)
        if not self.display.dirty:
            return
        if self.beat.playing:
            if not self._room_before_step(self.clock(), 0):
                return
            send_ms = self.display.send_ms()
            now = self.clock()      # Drawing and planning can run background work before the send.
            if not self._room_before_step(now, send_ms):
                return
        self.display.refresh(now)

    def _room_before_step(self, now, send_ms):
        """True if work of this duration can finish with the guard time before the next beat step."""
        due = self.beat.next_at
        return due is not None and due - now >= send_ms + SCREEN_GAP_MS

    def _play_beat_sounds(self, now):
        """Play the sounds of the steps that are due at `now`. Returns how many fired. A pass of the loop may call
        this more than once (tick() catches up before each late input), and the calls share one limit, _steps_left:
        after a stall the box plays two late steps, never a burst."""
        if not self.beat.pending(now):
            return 0                       # nothing due: most passes end here, and make no garbage
        due = self.beat.tick(now, self._steps_left)
        self._steps_left -= len(due)
        for i, (step, sounds) in enumerate(due):
            # A sound just played by hand and recorded on this step is not played again. Only if this step comes from
            # the pattern it was recorded into: if another pattern took over, its own note on this step is new.
            here = [n for n, (s, _) in self._skip_once.items() if s == step]
            heard = [n for n in here if self._skip_once[n][1] == self.beat.due_patterns[i]]
            for n in here:
                del self._skip_once[n]
            playing = [name for name in sounds if name not in self.controls.muted and name not in heard]
            # Pads held down with LIVE play again on this step, unless the step sounds them anyway. A pad is judged
            # by the time the step was meant to play: after a stall, a late step must not count the stall as holding.
            rolled = self.roll.due(self.beat.due_times[i], playing + heard)
            self._flash = set(n for n, name in enumerate(self.project["pads"])
                              if name and (name in sounds or name in rolled))
            self._flash_until = now + int(self.beat.step_ms())
            if self.display:
                self.display.hit(self._flash)
            for name in playing:
                self.play_sound(name)
            for name in rolled:
                self.play_sound(name)
                if name not in sounds:                         # (a muted step is on already: heard, nothing to record)
                    # After a stall two steps fire at once and the first may belong to the pattern that just
                    # ended, so the hit goes into the pattern this step came from, not the one showing now.
                    self._record_hit(name, step, now, self.beat.due_patterns[i])
            hooks.fire_step(step)
        return len(due)

    def _report_team_code_errors(self):
        for hook, line, text in hooks.errors:
            self.link.send({"err": {"hook": hook, "line": line, "text": text}})
            print(text)
            self._error("ERR L%s" % (line or "?"))
        del hooks.errors[:]

    # ---------- inputs ----------
    def _input(self, ev, now):
        kind = ev[0]
        # A pad or key event says when it really happened (hw.poll). The loop may be handling it late, and a roll
        # has to know whether a pad came up before or after the steps that came due meanwhile.
        self._input_at = at = ev[3] if len(ev) > 3 else now
        # Holds are timed (a tap, the SHIFT + PLAY save), so the controls are told when each key really moved, and a
        # timed job that fell due before this event runs first: a save that was held long enough still happens even
        # if the release that would cancel it is read in the same pass.
        for action in self.controls.tick(at):
            self._do(action, now)
        if kind == "pad":
            self._pad_event(ev[1], ev[2], now)
        elif kind == "key":
            self._key_event(ev[1], ev[2], now)
        elif kind == "soft":
            # Quiet: the S mark and the LIVE label already show it on the very next refresh (docs/box-ux.md B6).
            self.toasts.event("%s %s" % (ev[1], "ON" if ev[2] else "OFF"), self._now, quiet=True)
        elif kind == "lost_input":
            self._input_lost()
        elif kind == "swipe":
            self.link.event("swipe", dir=ev[1])
            self._gesture(self.project["hand"].get("swipe_" + ev[1], "none"), now)
            hooks.fire_swipe(ev[1])
        elif kind == "shake" or kind == "tap":
            self.link.event(kind)
            self._gesture(self.project["moves"].get(kind, "none"), now)
            if kind == "shake":
                hooks.fire_shake()
            else:
                hooks.fire_tap()

    def _input_lost(self):
        """The hardware's event queue overflowed, so some presses or releases are gone and nobody knows which.
        Treat every pad and key as up: a roll stops, held notes end, a held mode or SHIFT is let go. The next press
        starts clean."""
        self.log("some key presses were lost while the box was busy; every key is treated as let go")
        if self.controls.live:
            self._act_live(("live", False), self._now)     # close the take, so its hits are one undo as usual
        self.roll.clear()
        self.controls.all_keys_up()
        self.soft_shoulders.reset()
        for n in list(self._fired):
            self._pad_event(n, False, self._now)           # the release hook and the note off each press is owed
        for e in [e for e in self._held if e[0][0] == "pad"]:
            self._let_go_entry(e)                          # a held pad whose release was lost

    def _pad_event(self, n, down, now):
        self.link.event("pad", n=n, on=down)
        if down:
            fires = self.controls.pad_fires()                  # asked first: pad_down uses the same state
            for action in self.controls.pad_down(n, self.project["pads"], self._input_at, len(self.beat.patterns)):
                self._do(action, now)
            if fires:
                self._fired.add(n)
                self._hook_pad = n
                try:
                    hooks.fire_pad(n)
                finally:
                    self._hook_pad = None
                self._pad_note_on(n)
        else:
            self.roll.release(n, self._input_at)
            self.let_go_pad(n)                                 # a hold sound on this pad fades out
            if n in self._fired:                               # only presses that fired get a release
                self._fired.discard(n)
                hooks.fire_release(n)
            self._pad_note_off(n)

    def _key_event(self, name, down, now):
        self.link.event("key", name=name, on=down)
        at = self._input_at
        if down:
            self._knob_seen = (-1, -KNOB_SHOW_MS)              # a key ends a knob takeover: the mode shows at once
        actions = self.controls.key_down(name, at) if down else self.controls.key_up(name, at)
        for action in actions:
            self._do(action, now)
        if down:
            hooks.fire_key(name)

    def send_midi(self, status, a, b):
        """One MIDI message out on the project's channel, for team code (box.midi) and the knobs. Returns True
        if it went out. A write that fails never stops the loop or pauses a team's hook:
        midiout.py logs it once and keeps what must not be lost."""
        return self.midi_out.send(status, a, b, self.project["midi"]["channel"])

    def _pad_note_on(self, n):
        """A played pad sends its note, if MIDI is on. The note and channel are remembered only if the note on
        really went out, so the note off that follows always matches something the synth heard."""
        midi = self.project["midi"]
        if not midi["enabled"]:
            return
        note, channel = midi["pad_notes"][n], midi["channel"]
        if self.midi_out.send(MIDI_NOTE_ON, note, MIDI_VELOCITY, channel):
            self._midi_on[n] = (note, channel, self.midi_out.wipes(channel))

    def _pad_note_off(self, n):
        """The pad came up: end the note its press started, on the channel it started on (the app may have changed
        the pad's note or the channel while it was down)."""
        sent = self._midi_on.pop(n, None)
        if sent and self.midi_out.wipes(sent[1]) == sent[2]:   # unless "all notes off" has ended it already
            self.midi_out.send(MIDI_NOTE_OFF, sent[0], 0, sent[1])

    def _send_knob_midi(self):
        """With MIDI on, a knob that moved sends its controller number. This is the raw knob, whatever layer the
        knobs are in and whether or not the box is locked: like a pad's note, it only leaves the box."""
        moved = self.knob_cc.changes([self.hw.knob(i) for i in range(len(KNOB_NAMES))])   # read even when off
        if self.knob_cc.fresh and not self.controls.locked:
            self._knob_seen = (self.knob_cc.fresh[-1], self._now)   # caught or not, a turn shows on the screen
        midi = self.project["midi"]
        if not midi["enabled"]:
            return
        for i, value in moved:
            if not self.send_midi(MIDI_CC, midi["knob_cc"][i], value):
                self.knob_cc.forget(i)                         # it did not go out: try again on the next look

    def _knob_turned(self, i, name, raw, target, mapped):
        """Report which knob job changed and whether it came from the project."""
        self.controls.note_used()                              # a held mode key becomes a hold
        self.link.event("knob", k=name, v=round(raw, 3), t=target, mapped=mapped)
        self._knob_seen = (i, self._now)

    # ---------- actions: what controls.py asks for ----------
    # Each action is a tuple, its name first. "mode" and "shift" only change state in controls, so they have no
    # entry here. "select" has one: it posts the sound's name on the note line. Modes never toast.
    def _action_table(self):
        return {
            "play_pad": self._act_play_pad, "transport": self._act_transport, "save": self._act_save,
            "toast": self._act_toast, "select": self._act_select, "select_pattern": self._act_select_pattern,
            "chain": self._act_chain,
            "new_pattern": self._act_new_pattern, "toggle_step": self._act_toggle_step, "mute": self._act_mute,
            "tempo": self._act_tempo, "record": self._act_record, "live": self._act_live,
            "clear_sound": self._act_clear_sound, "copy_pattern": self._act_copy_pattern,
            "unmute_all": self._act_unmute_all, "reset_sound": self._act_reset_sound,
            "reset_tempo": self._act_reset_tempo, "undo": self._act_undo, "locked": self._act_locked,
        }

    def _do(self, action, now):
        act = self._actions.get(action[0])
        if act:
            act(action, now)

    def _act_play_pad(self, action, now):
        n = action[1]
        name = self.project["pads"][n]
        if not name:
            self._note("EMPTY")
            return
        recipe = self.project["sounds"].get(name)
        if recipe is not None and self._holds(recipe):
            self.hold_pad(n, name)
        else:
            self.play_sound(name)
        self._note(view.note_text(name))                        # the sound's name, left of the grid, for 1 s
        if now >= self._flash_until:
            self._flash = set()
        self._flash.add(n)
        self._flash_until = max(self._flash_until, now + FLASH_MS)
        if self.display:
            self.display.hit((n,))

    def _act_transport(self, action, now):
        self.beat.toggle_play(now)

    def _act_save(self, action, now):
        self.save()

    def _act_toast(self, action, now):
        text = action[1]
        if text == "HOLD TO SAVE":                             # the fill bar says it
            return
        if text.endswith(" EMPTY"):
            self._note("EMPTY")
        elif text == "TAP AGAIN":
            self._note("TAP %d" % self.controls.tap_count())
        elif text.startswith("NO PAT "):
            self._note("NO P" + text[7:])
        else:
            self._event(text)

    def _act_select(self, action, now):
        """A pad picked a sound (SOUND mode, or SHIFT + pad): its name in the note line."""
        name = self.project["pads"][action[1]]
        if name:
            self._note(view.note_text(name))

    def _act_select_pattern(self, action, now):
        """A pattern pad: switch now when stopped, or at the end of the bar while playing. One pattern picked on its
        own means "play this one", so a chain stops (the beat does that) and the box says so."""
        had_chain = bool(self.beat.chain)
        self.beat.queue(action[1])                             # the header shows P1>3 while it waits for the bar to end
        if had_chain:
            self._note("NO CHN")

    def _act_chain(self, action, now):
        """PATTERN held and a second, third... pad tapped: those patterns now play in that order, round and round."""
        self.beat.set_chain(list(action[1]))
        self._note("CHN %d" % len(self.beat.chain))            # how many bars long

    def _act_new_pattern(self, action, now):
        snap = self.beat.snapshot()
        if self.beat.add_empty():
            self.undo.remember(snap)
            self._note("NEW P%d" % (self.beat.current + 1))

    def _act_toggle_step(self, action, now):
        self.beat.toggle(action[1], action[2])

    def _act_mute(self, action, now):
        self._note("OFF" if action[2] else "ON")

    def _act_tempo(self, action, now):
        self.beat.tempo = action[1]                            # TEMPO mode's label shows it
        self._note("TAP %d" % self.controls.tap_count())

    def _act_record(self, action, now):
        """LIVE + pad: put the hit on the nearest step. Only while the beat plays, so there is a step to land on."""
        sound = action[1]
        if not self.beat.playing:
            return                                             # line A says PLAY TO REC
        step = self.beat.nearest_step(self._input_at)          # by the time the pad was really hit
        # A hit just before the downbeat goes on step 1 of the bar that is about to start. With a chain or a queued
        # pattern that bar is another pattern, so the hit is recorded there, where it will be heard.
        early_for_next_bar = step == 0 and self.beat.step == projectmod.STEPS - 1
        pattern = self.beat.next_bar_pattern() if early_for_next_bar else self.beat.current
        self._record_hit(sound, step, now, pattern)
        self.roll.press(action[2], sound, self._input_at)      # if the pad stays down it repeats on every step
        if step != self.beat.step:
            self._skip_once[sound] = (step, pattern)           # heard just now: don't play it again a moment later

    def _record_hit(self, sound, step, now, pattern=None):
        """Put one LIVE hit into the current pattern (or the one given), count it for this take."""
        self.beat.set_step(sound, step, True, pattern)
        self._live_hits += 1

    def _act_live(self, action, now):
        """LIVE goes down or up. A take is one undo step: the beat as it was when LIVE went down."""
        if action[1]:
            self._live_snap = self.beat.snapshot() if self.beat.playing else None
            self._live_hits = 0
            return
        self.roll.release_all(self._input_at)                  # LIVE came up: a pad still down stops repeating
        if self._live_hits:
            self.undo.remember(self._live_snap)
            self._event("+%d HITS" % self._live_hits)
        self._live_snap, self._live_hits = None, 0

    def _act_clear_sound(self, action, now):
        sel = self.selected_sound()
        if sel:
            snap = self.beat.snapshot()
            self.beat.clear_sound(sel)
            self.undo.remember(snap)
            self._confirm("CLR " + view.display_name(sel, 6))

    def _act_copy_pattern(self, action, now):
        snap = self.beat.snapshot()
        if self.beat.copy_pattern():
            self.undo.remember(snap)
            self._confirm("COPY>PAT %d" % (self.beat.current + 1))
        else:
            self._event("PATS FULL")

    def _act_unmute_all(self, action, now):
        self._event("ALL ON")

    def _act_reset_sound(self, action, now):
        """SHIFT + SOUND: the selected sound goes back to its recipe as loaded or last saved."""
        sel = self.selected_sound()
        saved = self._saved_sounds.get(sel) if sel else None
        if saved is None:
            return
        self.project["sounds"][sel].clear()                    # in place, so anything holding the recipe sees it
        self.project["sounds"][sel].update(projectmod.clone(saved))
        self._load_kit_tables()
        self.knobs.forget_bend(sel)
        self.moves.forget(sel)
        self.knobs.rearm()
        self._confirm("RESET " + view.display_name(sel, 4))

    def _act_reset_tempo(self, action, now):
        self.beat.tempo, self.beat.swing = self._saved_tempo
        self.knobs.rearm()
        self._confirm("RESET %d" % self.beat.tempo)

    def _act_undo(self, action, now):
        word = self.undo.swap()
        if word is None:
            self._event("NO UNDO")
            return
        self._confirm(word)
        self.knobs.rearm()

    def _act_locked(self, action, now):
        """A key pressed on a locked box. Say so, unless the team's own on_key is already answering it."""
        if hooks.has_key_hook() or now - self._locked_toast_at < LOCKED_TOAST_MS:
            return
        self._locked_toast_at = now
        self._confirm("LOCKED")

    # ---------- gestures: swipe, shake and tap do what the project says (mapping.ACTIONS) ----------
    def _gesture_table(self):
        return {
            "tempo_up": self._gesture_tempo_up, "tempo_down": self._gesture_tempo_down,
            "next_pattern": self._gesture_next_pattern, "prev_pattern": self._gesture_prev_pattern,
            "randomize": self._gesture_randomize, "clear": self._gesture_clear,
            "toggle_play": self.beat.toggle_play,
        }

    def _gesture(self, name, now):
        if not keymodel.allowed("gesture:" + name, self.controls.locked):
            return                                             # a locked box only starts and stops; the hooks still fired
        act = self._gestures.get(name)
        if act:
            act(now)

    def _nudge_tempo(self, bpm):
        self.beat.tempo += bpm
        self._event("%d BPM" % self.beat.tempo)

    def _gesture_tempo_up(self, now):
        self._nudge_tempo(TEMPO_NUDGE)

    def _gesture_tempo_down(self, now):
        self._nudge_tempo(-TEMPO_NUDGE)

    def _gesture_next_pattern(self, now):
        self.beat.next_pattern()
        self._event("PAT %d" % (self.beat.current + 1))

    def _gesture_prev_pattern(self, now):
        self.beat.prev_pattern()
        self._event("PAT %d" % (self.beat.current + 1))

    def _gesture_randomize(self, now):
        snap = self.beat.snapshot()
        names = [n for n in self.project["pads"][:RANDOM_PADS] if n]
        self.beat.randomize(names, random.random)
        self.undo.remember(snap)
        self._event("NEW BEAT")

    def _gesture_clear(self, now):
        snap = self.beat.snapshot()
        self.beat.clear()
        self.undo.remember(snap)
        self._event("CLEARED")

    # ---------- live link: what the box tells the app ----------
    def _stream(self):
        tx, ty = self.hw.tilt()
        self.link.send({"s": {"tilt": [round(tx, 2), round(ty, 2)], "prox": round(self.hw.proximity(), 2),
                              "light": round(self.hw.light(), 2),
                              "knobs": [round(self.hw.knob(i), 3) for i in range(3)]}})
        if self.beat.playing and self.beat.step != self._last_step_sent:
            self._last_step_sent = self.beat.step
            self.link.send({"step": self.beat.step, "pattern": self.beat.current})

    def _sound_names(self):
        """The project's sounds by name: what box.beat checks a pattern edit's sound against."""
        return self.project["sounds"]

    def _beat_changed(self, field):
        """The beat tells the engine what changed. Whoever stopped it (a key, a gesture, team code, the app), a
        stop ends every roll and forgets the hits waiting to be skipped: they belonged to the beat that just ended."""
        if field == "playing" and not self.beat.playing:
            self.roll.clear()
            self._skip_once = {}
            self._gc_due = False
            self._gc_plan.pause()
        if self.link.watching:
            self.link.send({"beat": field})

    # ---------- live-link commands from the app (docs/live-link.md) ----------
    def _command_table(self):
        return {
            "hello": self._cmd_hello, "watch": self._cmd_watch, "play": self._cmd_play, "beat": self._cmd_beat,
            "pad": self._cmd_pad, "dump": self._cmd_dump, "save": self._cmd_save, "record": self._cmd_record,
        }

    def _run_commands(self, commands):
        for msg in commands:
            self._command(msg)

    def _command(self, msg):
        """One command from the app. The app can send anything, so a command that fails is logged and dropped:
        it must never stop the loop. (KeyboardInterrupt and a reload are not Exceptions, so they still get through.)"""
        if not isinstance(msg, dict):
            return
        cmd = msg.get("cmd")
        handler = self._commands.get(cmd) if isinstance(cmd, str) else None
        try:
            if handler:
                handler(msg)
            elif "set" in msg:
                self._cmd_set(msg["set"], msg.get("v"))
        except Exception as e:
            self.log("command %s failed: %s" % (cmd if handler else "set", e))

    def _cmd_hello(self, msg):
        self.send_hello()
        self._mirror_again()

    def _cmd_watch(self, msg):
        self.link.watching = bool(msg.get("on", True))
        if self.link.watching:
            self._mirror_again()

    def _mirror_again(self):
        """The app (re)started: it has no screen yet, so the next draw sends it, even if the screen did not change."""
        self._mirrored = None
        self._next_mirror = 0

    def _cmd_play(self, msg):
        sound = msg.get("sound")
        if isinstance(sound, str):
            self.play_sound(sound)
        else:
            self.log("play needs a sound name, like {\"cmd\": \"play\", \"sound\": \"kick\"}")

    def _cmd_beat(self, msg):
        action = msg.get("action")
        if action == "play":
            self.beat.play(self.clock())
        elif action == "stop":
            self.beat.stop()

    def _cmd_pad(self, msg):
        if not self.assign_pad(msg.get("n"), msg.get("sound")):
            self.log("pad needs n from 0 to %d and a sound name or null, got n=%s sound=%s"
                     % (projectmod.PAD_COUNT - 1, msg.get("n"), msg.get("sound")))

    def _cmd_dump(self, msg):
        """The app pulls edits made on the box (STEP mode, LIVE recording)."""
        self.link.send({"project": self.snapshot()})

    def _cmd_save(self, msg):
        self.link.send({"saved": self.save()})

    def _cmd_set(self, path, value):
        try:
            err = self.settings.set(path, value)
        except Exception as e:                          # the app is waiting for this ack, so it always gets one
            err = "could not set %s: %s" % (path, e)
            self.log(err)
        if not err and path == "demo_lock":
            self._set_lock(value is True)
        if not err and isinstance(path, str) and path.startswith("sounds."):
            self._load_kit_tables()                    # a sound may now play a drum whose table is not loaded yet
        self.link.send({"ack": path, "ok": err is None, "error": err})

    def _set_lock(self, locked):
        was = self.controls.locked
        if locked and self.controls.live:
            # A LIVE take still open (LIVE held, or latched by its face-key chord) ends here, so its hits stay one
            # undo. Locking lets every key go, and a lock would otherwise end the take without closing it.
            self._act_live(("live", False), self._now)
        self.controls.locked = locked
        if locked:
            self.soft_shoulders.reset()                # the lock lets every key go: a latched SHIFT or LIVE too
        self.roll.clear()
        if was and not locked:
            self.knobs.rearm()                         # unlocked: the knobs must catch their settings again

    def _cmd_record(self, msg):
        """Record 2 seconds from the box mic into /sounds/<name>.wav and tell the app how it went."""
        name = mic.clean_name(msg.get("name"))
        if name is None:
            self._recorded(None, "use a short name with letters, numbers and _")
            return
        self._recorded(name, self._record_clip(name))

    def _record_clip(self, name, volume=1):
        """Record into /sounds/<name>.wav and say on the screen how it went. Returns what went wrong, or None."""
        try:
            clip = self._record_from_mic(volume)
        except (OSError, RuntimeError, MemoryError) as error:
            self._error("NO SOUND")
            return "could not record: %s" % error
        if clip is None:
            self._error("NO SOUND")
            return "no sound came in from the box mic"
        try:
            self.hw.stop_clips()                       # the file may be playing
            mic.write_clip(self.root, name, clip)
        except OSError as e:
            self._error("NO SAVE")
            return "could not save: %s (is the USB drive showing?)" % e
        self._confirm("GOT CLIP")
        return None

    def _clip_name(self, sound):
        """The file a sound's recording is in, without the .wav. ValueError if the sound is not a recording."""
        recipe = self.project["sounds"][sound]
        clip = recipe.get("clip") if recipe["wave"] == "clip" else None
        name = mic.clean_clip_name(clip[:-4]) if isinstance(clip, str) and clip.endswith(".wav") else None
        if name is None:
            raise ValueError("%s is not a recording. Pick a sound that is, or record a new one in the app" % sound)
        return name

    def record_sound(self, sound):
        """box.sounds[sound].record(): record over its clip. True if a sound was heard and saved."""
        error = self._record_clip(self._clip_name(sound), self.project["sounds"][sound]["volume"])
        if error:
            self.log("%s: %s" % (sound, error))
        return error is None

    def erase_sound(self, sound):
        """box.sounds[sound].erase(): throw its recording away. The sound stays, with nothing to play."""
        name = self._clip_name(sound)
        self.hw.stop_clips()
        try:
            mic.erase_clip(self.root, name)
        except OSError as e:
            self._error("NO SAVE")
            self.log("%s: could not erase: %s (is the USB drive showing?)" % (sound, e))

    def sound_recorded(self, sound):
        """box.sounds[sound].recorded: is there a recording to play?"""
        return mic.has_clip(self.root, self._clip_name(sound))

    def _record_from_mic(self, volume):
        """The recording stops the loop for 2 s, so the screen goes up first. Returns the clip, or None for silence."""
        now = self.clock()
        self._now = now
        self._mic = True
        self._confirm("RECORD 2S")
        self._draw(now)
        if self.display:
            self.display.force()
        try:
            raw = self.hw.record_samples()
            return mic.to_clip(raw, volume) if raw else None
        finally:
            self._mic = False
            self._now = self.clock()

    def _recorded(self, name, error):
        self.link.send({"recorded": name, "ok": error is None, "error": error})

    # ---------- screen ----------
    def _view_state(self, now):
        """Everything the screen depends on, as the plain dict view.build() reads."""
        c = self.controls
        beat = self.beat
        sel = self.selected_sound()
        queued = beat.queued
        knob_i, knob_at = self._knob_seen
        knob = None
        if knob_i >= 0 and now - knob_at < KNOB_SHOW_MS and not c.locked:
            line = self.knobs.lines()[knob_i]
            knob = line or None
        return {
            "pads": self.project["pads"], "sel": c.selected_pad, "muted": c.muted, "mode": c.mode,
            "held": c.km.held is not None, "shift": c.shift, "live": c.live, "locked": c.locked, "mic": self._mic,
            "playing": beat.playing, "head": beat.step, "pattern": beat.current + 1,
            "queued": None if queued is None else queued + 1, "pattern_count": len(beat.patterns),
            "chain": [i + 1 for i in beat.chain], "tempo": beat.tempo, "steps": self._steps_of(sel),
            "row_hits": self._row_hits(), "fired": self._flash if now < self._flash_until else (),
            "blink": (now // BLINK_MS) % 2 == 0, "beat_count": self._beat_count(), "knob": knob,
            "hook_paused": bool(hooks.paused()), "toast": self.toasts.screen(now), "note": self.toasts.note_text(now),
            "save_bar": c.save_progress(now), "glitch": now < self._glitch_until,
        }

    def _row_hits(self):
        """The step row: the steps where any sound in the current pattern plays. Worked out again only when a row
        string changed (a changed step always makes a new string), since reading them costs ms on the box."""
        rows = list(self.beat.pattern().values())
        last = self._hits_rows
        if last is not None and len(last) == len(rows) and all(a is b for a, b in zip(last, rows)):
            return self._hits
        self._hits_rows = rows
        hits = [False] * 16
        for row in rows:
            for i in range(min(16, len(row))):
                if row[i] == "x":
                    hits[i] = True
        self._hits = hits
        return hits

    def _steps_of(self, sound):
        """The 16 on/off steps of a sound in the current pattern, for the strip. The row string is replaced whenever a step
        changes, so the same string means the same steps: the list is built again only then (16 reads cost ~4 ms on the box)."""
        row = self.beat.pattern().get(sound) if sound else None
        if row is None:
            return NO_STEPS
        if row is not self._steps_row:
            self._steps_row = row
            self._steps = [c == "x" for c in row]
        return self._steps

    def _beat_count(self):
        """TEMPO mode's bottom row: the quarter note playing, or the taps counted so far."""
        if self.beat.playing:
            return max(0, self.beat.step) // 4 + 1
        return min(4, self.controls.tap_count())

    def _draw(self, now, stepped=False):
        self.display.step_ms = int(self.beat.step_ms())       # hit fades run over one step
        shown = view.build(self._view_state(now))
        self.display.show(shown)
        self._mirror(shown, now, stepped)

    def _mirror(self, shown, now, stepped):
        """Send the View to the app, so its picture of the box shows the same screen. Only while the app watches, only
        when it changed, and at most every SCREEN_MIRROR_MS. While the beat plays it goes right after a step, like the
        OLED send: a change held back here goes with a later draw (every SCREEN_MS, or the next step)."""
        if not self.link.watching:
            self._mirrored = None          # when the app watches again it gets the screen at once
            return
        if not getattr(self.display, "ok", True):
            return                         # the screen is not working: the app has nothing real to copy
        if shown == self._mirrored or now < self._next_mirror or (self.beat.playing and not stepped):
            return
        self._mirrored = shown
        self._next_mirror = now + SCREEN_MIRROR_MS
        self.link.send({"screen": {"view": shown, "splash": None}})

