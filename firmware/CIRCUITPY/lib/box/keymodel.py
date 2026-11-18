# Hold-or-tap for the five mode keys, the SHIFT help-sheet timer, and the demo-lock policy. Pure Python.
# The rules are in docs/box-ux.md (A2, A6, A7). Times are whole ms, like everywhere in the engine.
#
#   Tap a mode key (under TAP_MS, no pad used): the mode stays on until you tap it again.
#   Hold a mode key, use pads, let go: you go back to where you were.
#   Hold it for a long time without using anything: a peek, you go back too.
TAP_MS = 350                 # a press shorter than this, with nothing used, is a tap
SHEET_MS = 400               # SHIFT held this long with nothing used shows the help sheet
MODE_KEYS = ("SOUND", "PATTERN", "TEMPO", "STEP", "MUTE")

# What still works on a demo-locked box. Everything not listed here is blocked (docs/box-ux.md A6).
LOCK_ALLOWED = frozenset(("pad", "play", "gesture:toggle_play", "hook", "key_hook", "box_api", "link"))


def allowed(action, locked):
    """May this input do its built-in job? Only the demo lock blocks anything. Team code and hooks always run."""
    return not locked or action in LOCK_ALLOWED


def pad_fires(locked, shift, live, mode):
    """Does a pad press fire on_pad and send MIDI? Yes at home, with LIVE held and on a locked box.
    No inside a mode (the pad is doing a job there) and no with SHIFT held (a quiet select)."""
    if locked:
        return True
    if shift:
        return False
    return live or mode is None


class KeyModel:
    def __init__(self):
        self.reset()

    def reset(self):
        self.mode = None          # None = HOME
        self.home = None          # the mode to go back to when a hold ends
        self.held = None          # the mode key that is down right now
        self.held_at = 0
        self.used = False         # did anything happen while that key was down?
        self.shift = False
        self.shift_at = 0
        self.shift_used = False
        self.live = False
        self._skip_up = set()     # keys whose next release means nothing (a SHIFT job, or a hold that was taken over)

    # ---------- mode keys ----------
    def mode_down(self, key, now):
        """A mode key went down. The mode changes at once. Returns True if the mode changed."""
        before = self.mode
        if self.held is None:
            self.home = self.mode
        else:
            self._skip_up.add(self.held)      # a second key takes the hold; the first one's release is ignored
        self._skip_up.discard(key)
        self.held, self.held_at, self.used = key, now, False
        self.mode = key
        return before != self.mode

    def mode_up(self, key, now):
        """A mode key went up. Returns True if the mode changed."""
        if key in self._skip_up:
            self._skip_up.discard(key)
            return False
        if self.held != key:
            return False
        tap = not self.used and now - self.held_at < TAP_MS
        before = self.mode
        self.held = None
        if tap:
            self.mode = None if self.home == key else key
        else:
            self.mode = self.home
        return before != self.mode

    def ignore_up(self, key):
        """Do nothing when this key is let go (its press was a SHIFT job, or was refused)."""
        self._skip_up.add(key)

    def consume_up(self, key):
        """True (once) if the release of this key is to be ignored."""
        if key in self._skip_up:
            self._skip_up.discard(key)
            return True
        return False

    def note_used(self):
        """Something happened while a mode key is down: a pad, a knob taking over, a SHIFT job, LIVE.
        Then letting go of the key goes back, however short the press was."""
        if self.held is not None:
            self.used = True
        self.shift_used = True

    # ---------- SHIFT ----------
    def shift_down(self, now):
        self.shift, self.shift_at, self.shift_used = True, now, False

    def shift_up(self):
        self.shift = False

    def sheet_visible(self, now):
        return self.shift and not self.shift_used and now - self.shift_at >= SHEET_MS
