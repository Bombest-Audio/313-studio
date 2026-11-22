# The takeover's one message slot, and the note line under the label. Pure Python. Rules: docs/box-ux.md B6 and B7.
#
# Three priorities. A new message takes the slot if it is as important as what is there, or what is there has run out.
# A less important one is dropped, except team text (box.screen.text), which waits one deep. Mode changes never post.
# Messages posted before the boot ends (on_start text, load errors) wait, and their timers start when the boot ends.
# The note line is a slot of its own: a reply to a pad tap inside a mode (SNARE, OFF, TAP 2, NEW P4). It never replaces
# a takeover, and a takeover never clears it. A quiet message (the soft SHIFT and LIVE chords) is kept for current() but
# never reaches the screen: the S mark and the LIVE label already show it.
ERROR, CONFIRM, EVENT = 3, 2, 1
MS = {ERROR: 2500, CONFIRM: 1500, EVENT: 1000}
NOTE_MS = 1000
COLS = 10                      # a takeover holds 10 characters


class Toasts:
    def __init__(self):
        self._text = ""
        self._prio = 0
        self._until = 0
        self._cur_team = False  # is the text in the slot team text?
        self._team = None      # (text, ms): team text waiting for the slot, one deep
        self._held = False     # the boot is running: keep everything back
        self._pending = []     # posts made while held, in order
        self._note = ""        # the note line, and when it ends
        self._note_until = 0
        self._quiet = None     # (text, priority, until, posted): a message for current() only, never drawn
        self._seq = 0          # counts posts, so current() can tell which of the slot and the quiet one is newer
        self._slot_seq = 0

    # ---------- posting ----------
    def post(self, text, prio, now, ms=None, team=False, quiet=False):
        """Say something in a takeover. ms: how long (default by priority). quiet: keep it off the screen."""
        text = text[:COLS]
        ms = MS[prio] if ms is None else ms
        self._seq += 1
        if quiet:
            self._quiet = (text, prio, now + ms, self._seq)
            return
        if self._held:
            self._pending.append((text, prio, ms, team))
            return
        if self._open(now) or prio >= self._prio:
            if not self._open(now) and self._cur_team and not team:
                self._team = (self._text, self._until - now)     # team text pushed out early waits for what is left
            self._text, self._prio, self._until = text, prio, now + ms
            self._cur_team = team
            self._slot_seq = self._seq
        elif team:
            self._team = (text, ms)

    def error(self, text, now):
        self.post(text, ERROR, now)

    def confirm(self, text, now, ms=None):
        self.post(text, CONFIRM, now, ms)

    def event(self, text, now, quiet=False):
        self.post(text, EVENT, now, quiet=quiet)

    def note(self, text, now):
        """A reply in the note line under the label, for 1 s. The newest note wins."""
        self._note, self._note_until = text, now + NOTE_MS

    def team(self, text, seconds, now):
        """box.screen.text: confirm priority for the seconds the team asked for. Waits one deep behind an error."""
        self.post(text, CONFIRM, now, int(seconds * 1000), team=True)

    def clear(self, now):
        """box.screen.clear(): drop confirm and event messages, and any waiting team text. Errors stay."""
        self._team = None
        self._pending = [p for p in self._pending if p[1] > CONFIRM]
        if self._prio <= CONFIRM:
            self._text, self._prio, self._until = "", 0, 0

    # ---------- boot ----------
    def hold(self):
        """Keep posts back until release(). The boot animation owns the screen until then."""
        self._held = True

    def release(self, now):
        self._held = False
        pending, self._pending = self._pending, []
        for text, prio, ms, team in pending:
            self.post(text, prio, now, ms, team)

    # ---------- reading ----------
    def _open(self, now):
        """True if the slot is free: nothing there, or what was there has run out."""
        return not self._text or now >= self._until

    def current(self, now):
        """(text, priority) of the newest message still running, quiet ones included, or None."""
        shown = self.screen(now)
        q = self._quiet
        if q and now < q[2] and (shown is None or q[3] > self._slot_seq):
            return (q[0], q[1])
        return shown

    def note_text(self, now):
        """The note line's text now, or ""."""
        return self._note if now < self._note_until else ""

    def screen(self, now):
        """(text, priority) for the takeover now, or None. Moves waiting team text into the slot."""
        if self._text and now >= self._until:
            self._text, self._prio = "", 0
        if not self._text and self._team:
            text, ms = self._team
            self._team = None
            self._text, self._prio, self._until = text, CONFIRM, now + ms
            self._cur_team = True
            self._seq += 1
            self._slot_seq = self._seq
        return (self._text, self._prio) if self._text else None


def display_name(name, room=COLS):
    """A sound name for the screen: capitals, underscores as spaces, cut to fit. None shows as a dash."""
    if not name:
        return "-"
    return name.upper().replace("_", " ")[:room]
