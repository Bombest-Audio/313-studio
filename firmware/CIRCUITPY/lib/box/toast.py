# The big line's one message slot. Pure Python. Rules: docs/box-ux.md B7.
#
# Three priorities. A new message takes the slot if it is as important as what is there, or what is there has run out.
# A less important one is dropped, except team text (box.screen.text), which waits one deep. Mode changes never post.
# Messages posted before the boot ends (on_start text, load errors) wait, and their timers start when the boot ends.
ERROR, CONFIRM, EVENT = 3, 2, 1
MS = {ERROR: 2500, CONFIRM: 1500, EVENT: 1000}
COLS = 10                      # the big line holds 10 characters at scale 2


class Toasts:
    def __init__(self):
        self._text = ""
        self._prio = 0
        self._until = 0
        self._cur_team = False  # is the text in the slot team text?
        self._team = None      # (text, ms): team text waiting for the slot, one deep
        self._held = False     # the boot is running: keep everything back
        self._pending = []     # posts made while held, in order
        self._team_last = ""   # the last team text, for play_view "message"

    # ---------- posting ----------
    def post(self, text, prio, now, ms=None, team=False):
        """Say something in the big line. ms: how long (default by priority)."""
        text = text[:COLS]
        ms = MS[prio] if ms is None else ms
        if team:
            self._team_last = text
        if self._held:
            self._pending.append((text, prio, ms, team))
            return
        if self._open(now) or prio >= self._prio:
            if not self._open(now) and self._cur_team and not team:
                self._team = (self._text, self._until - now)     # team text pushed out early waits for what is left
            self._text, self._prio, self._until = text, prio, now + ms
            self._cur_team = team
        elif team:
            self._team = (text, ms)

    def error(self, text, now):
        self.post(text, ERROR, now)

    def confirm(self, text, now, ms=None):
        self.post(text, CONFIRM, now, ms)

    def event(self, text, now):
        self.post(text, EVENT, now)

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
        """(text, priority) to show now, or None to show the resting text. Moves waiting team text into the slot."""
        if self._text and now >= self._until:
            self._text, self._prio = "", 0
        if not self._text and self._team:
            text, ms = self._team
            self._team = None
            self._text, self._prio, self._until = text, CONFIRM, now + ms
            self._cur_team = True
        return (self._text, self._prio) if self._text else None

    @property
    def last_team_text(self):
        return self._team_last


def resting(mode, sound, pattern, tempo, play_view, last_team_text):
    """The big line when nothing is posted. `sound` is the selected sound's name or None. pattern is 1-based."""
    if mode == "PATTERN":
        return "PATTERN %d" % pattern
    if mode == "TEMPO":
        return "%d BPM" % tempo
    if mode is None and play_view == "bpm":
        return "%d BPM" % tempo
    if mode is None and play_view == "message" and last_team_text:
        return last_team_text[:COLS]
    return display_name(sound)


def display_name(name, room=COLS):
    """A sound name for the screen: capitals, underscores as spaces, cut to fit. None shows as a dash."""
    if not name:
        return "-"
    return name.upper().replace("_", " ")[:room]
