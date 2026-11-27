# The three knobs: what each one drives right now, and catch pickup (docs/box-ux.md A4). Pure Python.
# A knob does nothing until it reaches the setting it controls, so touching it never makes a setting jump. Two
# exceptions: SHIFT + knob 1 bends the selected sound's pitch from where it was, by how far the knob has moved since
# SHIFT; and a knob whose job says follow_at_start (knob 3, the volume) takes its own position at power-on.
from . import keymodel, mapping
from . import project as projectmod
from .controls import KNOB_NAMES

BEND_START = 0.03           # SHIFT + TONE: the knob must move this far before the bend starts
PITCH_MIN, PITCH_MAX = 20, 12000
COUNT = len(KNOB_NAMES)


class KnobPickup:
    def __init__(self, controls, settings, read, turned):
        """read(i): knob i's position, 0 to 1. turned(i, name, raw, target): called when a knob changed a setting;
        target is the job it did ("volume", "selected.pitch", or the project's own mapping target)."""
        self._controls = controls
        self._settings = settings
        self._read = read
        self._turned = turned
        self.caught = [False] * COUNT      # has each knob reached the setting it drives?
        self.arrow = [""] * COUNT          # "<" or ">" while a knob has not caught its setting yet
        self._prev = [None] * COUNT
        self._applied = [None] * COUNT     # the last value each knob set (semitones, for a bend)
        self._start = [None] * COUNT       # where each knob was when this layer began: a bend counts from here
        self._bend_base = {}               # sound name -> its pitch when the bend began
        self._layer = "normal"
        self._selected = 0
        self._started = False              # the first update has run: follow_at_start is used up

    def rearm(self, paths=None):
        """Every knob must catch its setting again before it changes anything. Call whenever a knob's job or the
        setting under it changes: a new layer, a new selected sound, an unlock, a reset, an undo. With paths (some
        settings that changed), only the knobs that drive one of them: a moving effect leaves the others alone."""
        for i in range(COUNT):
            if paths is None or self._settings.path(self._spec(i).get("target", "none")) in paths:
                self.caught[i] = False
                self.arrow[i] = ""
                self._prev[i] = None
                self._applied[i] = None

    def forget_bend(self, sound):
        """The sound's pitch was reset: the next bend starts from the new pitch."""
        self._bend_base.pop(sound, None)

    def update(self):
        """Read the knobs and apply what they drive. A locked box only takes the volume knob: a demo still needs its
        volume set."""
        c = self._controls
        locked = not keymodel.allowed("knob", c.locked)    # demo lock: only pads, PLAY and the volume change anything
        layer = c.knob_layer()
        if layer != self._layer or c.selected_pad != self._selected:
            self._layer, self._selected = layer, c.selected_pad
            self.rearm()
            self._start = [self._read(i) for i in range(COUNT)]
            self._bend_base = {}
        starting = not self._started
        self._started = True
        for i, name in enumerate(KNOB_NAMES):
            raw = self._read(i)
            spec = self._spec(i)
            if locked and spec.get("target") != "volume":
                continue
            if starting and spec.get("follow_at_start"):
                self._follow(i, raw, spec)
                continue
            if "bend" in spec:
                self._bend(i, name, raw, spec)
            else:
                self._catch(i, name, raw, spec)

    def lines(self):
        """The three knob lines for the screen: (label, value, arrow) each, or () for a knob that drives nothing."""
        out = []
        for i in range(COUNT):
            spec = self._spec(i)
            if "bend" in spec:
                semis = self._applied[i] if self._applied[i] is not None else 0
                out.append(("PITCH", "%+d" % round(semis), ""))
                continue
            path = self._settings.path(spec.get("target", "none"))
            current = self._settings.get(path) if path else None
            if current is None:
                out.append(())
                continue
            label, value = mapping.knob_parts(path, current)
            out.append((label, value, "" if self.caught[i] else self.arrow[i]))
        return out

    def _spec(self, i):
        return self._controls.knob_spec(i, self._settings.project["knobs"])

    def _catch(self, i, name, raw, spec):
        settings = self._settings
        target = spec.get("target", "none")
        path = settings.path(target)
        if not path:
            return
        prev = self._prev[i]
        self._prev[i] = raw
        if not self.caught[i]:
            current = settings.get(path)
            if current is None:
                return
            want = mapping.inverse(current, spec, path)
            if not mapping.caught(raw, prev, want):
                self.arrow[i] = "<" if raw > want else ">"       # which way to turn to catch it
                return
            self.caught[i] = True
            self.arrow[i] = ""
            if abs(raw - want) <= mapping.PICKUP:
                self._applied[i] = mapping.knob_setting(raw, spec, path)   # resting on the setting: nothing to change
                return
        value = mapping.knob_setting(raw, spec, path)
        if mapping.changed_enough(self._applied[i], value, spec.get("min", 0), spec.get("max", 1)):
            self._applied[i] = value
            settings.apply(target, value)
            self._turned(i, name, raw, target)

    def _follow(self, i, raw, spec):
        """Power-on: the setting takes the knob's position quietly (no knob event, no takeover on the screen), and the
        knob counts as caught."""
        path = self._settings.path(spec["target"])
        if not path:
            return
        value = mapping.knob_setting(raw, spec, path)
        self._settings.apply(spec["target"], value)
        self.caught[i] = True
        self.arrow[i] = ""
        self._prev[i] = raw
        self._applied[i] = value

    def _bend(self, i, name, raw, spec):
        sound = self._settings.selected_sound()
        start = self._start[i]
        if not sound or start is None:
            return
        if self._applied[i] is None and abs(raw - start) < BEND_START:
            return                                               # a bend starts when the knob really moves
        semis = (raw - start) * spec["bend"]
        if not mapping.changed_enough(self._applied[i], semis, -spec["bend"], spec["bend"]):
            return
        self._applied[i] = semis
        project = self._settings.project
        base = self._bend_base.setdefault(sound, project["sounds"][sound]["pitch"])
        pitch = projectmod.clamp(base * (2 ** (semis / 12.0)), PITCH_MIN, PITCH_MAX)
        projectmod.set_path(project, "sounds.%s.pitch" % sound, round(pitch, 2))
        self._turned(i, name, raw, spec["target"])
