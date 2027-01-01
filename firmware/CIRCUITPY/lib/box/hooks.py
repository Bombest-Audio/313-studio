# Hooks: how a team's my_box.py adds behaviour. Decorators register functions; the engine calls them
# through safe_call, so a crash in team code is caught, reported and that one hook is paused until the next Run.
# Pure Python: no hardware imports.

_pad = []          # fn(n)
_release = []      # fn(n)
_key = []          # fn(name)  e.g. "PLAY", "SHIFT"
_swipe = {}        # direction -> [fn()]
_shake = []
_tap = []
_start = []
_step = []         # fn(n): every beat step, n = 0..15
_timers = []       # [period_ms, next_at_ms, fn]
_disabled = set()  # ids of hooks that crashed
errors = []        # (hook name, line or None, message), newest last; the engine reports and clears it
typo_check = None  # set by box/__init__.py: returns a message if team code set a name that is not there, else None


def _add(lst, fn, again):
    """Register fn in hooks. AI-written code often puts empty brackets on a hook, @box.on_pad(): then fn is None and
    the hook itself is handed back, so the def below still gets registered."""
    if fn is None:
        return again
    lst.append(fn)
    return fn


def on_pad(fn=None):
    """@box.on_pad -> fn(n) when pad n (0-15) is hit."""
    return _add(_pad, fn, on_pad)


def on_release(fn=None):
    return _add(_release, fn, on_release)


def on_key(fn=None):
    """@box.on_key -> fn(name) when a function key is pressed: SOUND, PATTERN, TEMPO, STEP, MUTE, PLAY, SHIFT, LIVE."""
    return _add(_key, fn, on_key)


def on_swipe(direction):
    """@box.on_swipe("up") -> fn() on a hand swipe: up, down, left or right."""
    if not isinstance(direction, str):        # @box.on_swipe with no brackets hands over the def itself
        raise TypeError('on_swipe needs a direction in brackets, like @box.on_swipe("up")')
    direction = direction.lower()
    if direction not in ("up", "down", "left", "right"):
        raise ValueError("swipe direction must be up, down, left or right")

    def register(fn):
        _swipe.setdefault(direction, []).append(fn)
        return fn
    return register


def on_shake(fn=None):
    return _add(_shake, fn, on_shake)


def on_tap(fn=None):
    return _add(_tap, fn, on_tap)


def on_start(fn=None):
    return _add(_start, fn, on_start)


def on_step(fn=None):
    """@box.on_step -> fn(n) on every step of the beat while it plays, n = 0..15. Play a bassline or an arp here."""
    return _add(_step, fn, on_step)


def fire_step(n):
    for fn in _step:
        safe_call(fn, n)


def every(seconds):
    """@box.every(0.05) -> fn() repeatedly. Shortest period is 0.02 s (50 times a second)."""
    if callable(seconds):                     # @box.every with no brackets hands over the def itself
        raise TypeError("every needs how often in seconds, in brackets, like @box.every(0.5)")
    period = max(int(round(float(seconds) * 1000)), 20)     # teams write seconds; the engine counts whole ms

    def register(fn):
        _timers.append([period, None, fn])
        return fn
    return register


def reset():
    """Forget all hooks (before re-importing my_box.py)."""
    for lst in (_pad, _release, _key, _shake, _tap, _start, _step, _timers):
        del lst[:]
    _swipe.clear()
    _disabled.clear()
    del errors[:]


def _name(fn):
    return getattr(fn, "__name__", "hook")


def error_line(text, filename="my_box.py"):
    """Last 'File "my_box.py", line N' in a traceback, or None."""
    line = None
    marker = 'File "'
    for row in text.split("\n"):
        i = row.find(marker)
        if i >= 0 and filename in row[i:]:
            j = row.find("line ", i)
            if j >= 0:
                digits = ""
                for c in row[j + 5:]:
                    if c.isdigit():
                        digits += c
                    else:
                        break
                if digits:
                    line = int(digits)
    return line


def format_exc(e):
    try:
        import traceback
        if hasattr(traceback, "format_exception"):
            try:
                return "".join(traceback.format_exception(e))          # CircuitPython 8+, CPython 3.10+
            except TypeError:
                return "".join(traceback.format_exception(type(e), e, e.__traceback__))
    except ImportError:
        pass
    return "%s: %s" % (type(e).__name__, e)


def _typo():
    try:
        return typo_check() if typo_check else None
    except Exception as e:  # what it looks at is in the team's hands
        return format_exc(e)


def safe_call(fn, *args):
    if id(fn) in _disabled:
        return
    text = None
    try:
        fn(*args)
    except Exception as e:  # team code: never let it stop the engine
        text = format_exc(e)
    typo = _typo()      # asked after a crash too, so the next hook is not blamed for it
    text = text or typo
    if text:
        _disabled.add(id(fn))
        errors.append((_name(fn), error_line(text), text))


def fire_pad(n):
    for fn in _pad:
        safe_call(fn, n)


def fire_release(n):
    for fn in _release:
        safe_call(fn, n)


def paused():
    """True while any team hook is switched off because it crashed. The screen shows a ! for it."""
    return bool(_disabled)


def has_key_hook():
    return bool(_key)


def fire_key(name):
    for fn in _key:
        safe_call(fn, name)


def fire_swipe(direction):
    for fn in _swipe.get(direction, ()):
        safe_call(fn)


def fire_shake():
    for fn in _shake:
        safe_call(fn)


def fire_tap():
    for fn in _tap:
        safe_call(fn)


def fire_start():
    typo = _typo()      # from a line outside every hook, so no hook is paused for it
    if typo:
        errors.append(("my_box.py", None, typo))
    for fn in _start:
        safe_call(fn)


def run_timers(now, clock=None):
    """now: the time in whole ms. clock() reads it again after a timer ran, because a timer can take seconds (it
    recorded something)."""
    for t in _timers:
        if t[1] is None:
            t[1] = now
        if now >= t[1]:
            safe_call(t[2])
            if clock:
                now = clock()
            t[1] += t[0]
            if t[1] < now:            # fell behind (slow hook): skip ahead instead of firing in a burst
                t[1] = now + t[0]


def summary():
    names = [_name(f) for f in _pad + _release + _key + _shake + _tap + _start + _step] + \
        [_name(t[2]) for t in _timers]
    for fns in _swipe.values():
        names += [_name(f) for f in fns]
    return names
