# Checks a value the app wants to set (docs/live-link.md "set") before it touches the project.
# Pure Python. The app can send anything, so a wrong kind of value must be refused with a plain message, never
# stored: a string in a number slot crashes the main loop later, far from the line that caused it.
# The rules for each setting are the ones project.normalize() applies to a file, so a live set and a saved
# project agree. Nothing here changes the project. checked_value() returns what to store.
from . import project as projectmod

TEXT_KEYS = ("name", "personality")
CHECKERS = {
    "fx": projectmod.check_fx, "screen": projectmod.check_screen,
    "midi": projectmod.check_midi, "moves": projectmod.check_moves,
}
MAPPING_PATHS = {"knobs": None, "moves": ("tilt_x", "tilt_y"), "hand": ("distance",)}   # None = every item
NULLABLE = ("screen.logo",)          # may hold a list now and be set back to None
KIND_WORDS = {
    "bool": "true or false", "number": "a number", "text": "text", "list": "a list", "dict": "a group of settings",
}
TAILS = ("; using ", "; logo ignored", "; layer ignored")   # what the file loader does next; a refused set does nothing
# Sets that arrive in two parts (wave, then the clip or the drum): the first part alone is not refused.
HALF_DONE = ("names no clip file", "names no drum", "should name a drum")


is_number = projectmod.is_number


def is_index(v):
    """A whole number that is not a bool. JSON from the app gives 3, a hand-made message could give 3.0."""
    return isinstance(v, (int, float)) and not isinstance(v, bool) and v == v and v not in (float("inf"), float("-inf")) \
        and v == int(v)


def _kind(v):
    if isinstance(v, bool):
        return "bool"
    if isinstance(v, (int, float)):
        return "number"
    if isinstance(v, str):
        return "text"
    if isinstance(v, list):
        return "list"
    if isinstance(v, dict):
        return "dict"
    return "none"


def _plain(text):
    for tail in TAILS:
        text = text.split(tail)[0]
    return text


def _has_bad_number(v):
    if isinstance(v, float):
        return not is_number(v)
    if isinstance(v, list):
        return any(_has_bad_number(x) for x in v)
    if isinstance(v, dict):
        return any(_has_bad_number(x) for x in v.values())
    return False


def _fresh(old_errors, new_errors):
    """The problems the new value added. A project that already had a warning is not blamed for it."""
    return [e for e in new_errors if e not in old_errors]


def _refuse(errors):
    return _plain(errors[0])


def _parts(path):
    parts = path.split(".")
    if not path or "" in parts:
        return None
    return parts


def _lookup(node, parts):
    """The value at parts inside node, or (False, None) if there is no such item."""
    for key in parts:
        if isinstance(node, dict) and key in node:
            node = node[key]
        elif isinstance(node, list) and key.isdigit() and int(key) < len(node):
            node = node[int(key)]
        else:
            return False, None
    return True, node


def _same_kind(path, old, value):
    """None when value is the same kind of thing as old, else the refusal."""
    want, got = _kind(old), _kind(value)
    if want == "none" or path in NULLABLE:
        return None
    if got != want:
        return "%s should be %s" % (path, KIND_WORDS[want])
    if want == "dict":
        for key in value:
            if key not in old:
                return "no such setting: %s.%s" % (path, key)
    return None


def _check_mapping(mapping, where, errors):
    if not isinstance(mapping, dict):
        errors.append("%s should be a group with target, min and max" % where)
        return
    if not isinstance(mapping.get("target"), str):
        errors.append("%s.target should be text" % where)
    for key in ("min", "max"):
        if not is_number(mapping.get(key)):
            errors.append("%s.%s should be a number" % (where, key))


def _check_mappings(section, node, errors):
    names = MAPPING_PATHS.get(section, ())
    if names is None:
        names = list(node.keys())
    for name in names or ():
        _check_mapping(node.get(name), "%s.%s" % (section, name), errors)


def _section_value(project, section, path, parts, value):
    """knobs, moves, hand, fx, screen, midi: change a copy of the section, run its checks, return the stored value."""
    if len(parts) < 2:
        return "set one setting inside %s, not all of it" % section, None
    old_section = project[section]
    found, old = _lookup(old_section, parts[1:])
    if not found:
        return "no such setting: " + path, None
    err = _same_kind(path, old, value)
    if err:
        return err, None
    candidate = projectmod.clone(old_section)
    holder = {section: candidate}
    err = projectmod.set_path(holder, path, value)
    if err:
        return err, None
    before, after = [], []
    for node, errors in ((projectmod.clone(old_section), before), (candidate, after)):
        if section in CHECKERS:
            CHECKERS[section](node, errors)
        if section in MAPPING_PATHS:
            _check_mappings(section, node, errors)
    fresh = _fresh(before, after)
    if fresh:
        return _refuse(fresh), None
    return None, _lookup(candidate, parts[1:])[1]


def _sound_value(project, path, parts, value, kit=None):
    sounds = project["sounds"]
    if len(parts) < 2:
        return "set one setting inside sounds, not all of them", None
    name = parts[1]
    if name not in sounds:
        return "no sound called " + name, None
    if len(parts) == 2:
        if not isinstance(value, dict):
            return "%s should be %s" % (path, KIND_WORDS["dict"]), None
        for key in value:
            if key not in projectmod.SOUND_DEFAULTS and key not in projectmod.EDIT_KEYS:
                return "no such setting: %s.%s" % (path, key), None
        raw = value
    else:
        found, old = _lookup(sounds[name], parts[2:])
        if not found:
            return "no such setting: " + path, None
        raw = projectmod.clone(sounds[name])
        err = projectmod.set_path({"sounds": {name: raw}}, path, value)
        if err:
            return err, None
        if parts[2] == "pitch":
            raw["note"] = None                     # a pitch in Hz replaces the note; else the note would win again
        if parts[2] in ("choke", "clip", "kit") and value is not None and not isinstance(value, str):
            return "%s should be text, or null for none" % path, None
    errors, before = [], []
    projectmod.normalize_sound(projectmod.clone(sounds[name]), name, before, kit)
    normal = projectmod.normalize_sound(projectmod.clone(raw), name, errors, kit)
    fresh = [e for e in _fresh(before, errors) if not any(h in e for h in HALF_DONE)]
    if fresh:
        return _refuse(fresh), None
    return None, normal if len(parts) == 2 else _lookup(normal, parts[2:])[1]


def _pad_value(project, path, parts, value):
    if len(parts) != 2:
        return "set one pad, like pads.3", None
    if not parts[1].isdigit() or int(parts[1]) >= projectmod.PAD_COUNT:
        return "pad number should be 0 to %d" % (projectmod.PAD_COUNT - 1), None
    if value is not None and not (isinstance(value, str) and value in project["sounds"]):
        return "%s should be a sound name, or null for none" % path, None
    return None, value


def _number_in(value, lo, hi, path):
    errors = []
    projectmod._num({"v": value}, "v", lo, hi, errors, path)
    return (errors[0].replace(path + ".v", path, 1), None) if errors else (None, value)


def beat_value(path, value, beat, sound_names):
    """Check a set of beat.tempo, beat.swing, beat.current, beat.chain or beat.patterns.<n>.<sound>.
    beat is the live Beat. Returns (error, value to store)."""
    parts = _parts(path) if isinstance(path, str) else None
    if parts is None:
        return "the path should be text like 'beat.tempo'", None
    if parts[1:] == ["tempo"]:
        return _number_in(value, projectmod.TEMPO_MIN, projectmod.TEMPO_MAX, path)
    if parts[1:] == ["swing"]:
        return _number_in(value, 0, projectmod.SWING_MAX, path)
    if parts[1:] == ["current"]:
        if not is_index(value):
            return "%s should be a whole number" % path, None
        if not 0 <= value < len(beat.patterns):
            return "%s should be 0 to %d" % (path, len(beat.patterns) - 1), None
        return None, int(value)
    if parts[1:] == ["chain"]:
        if not isinstance(value, list) or not all(is_index(i) for i in value):
            return "%s should be a list of pattern numbers" % path, None
        if not all(0 <= i < len(beat.patterns) for i in value):
            return "%s holds a pattern that does not exist" % path, None
        return None, [int(i) for i in value]
    if len(parts) == 4 and parts[1] == "patterns":
        if not parts[2].isdigit() or int(parts[2]) >= projectmod.MAX_PATTERNS:
            return "pattern number should be 0 to %d" % (projectmod.MAX_PATTERNS - 1), None
        if parts[3] not in sound_names:
            return "no sound called " + parts[3], None
        if not isinstance(value, str):
            return "%s should be a 16-character string like 'x...x...'" % path, None
        return None, value
    if parts[1:2] == ["patterns"]:
        return "use beat.patterns.<index>.<sound>", None
    return "no such setting: " + path, None


def checked_value(project, path, value, kit=None):
    """Check a set from the app. Returns (error, value to store): error is a message when the set is refused.
    The beat is checked by beat_value(). Everything else lives in the project dict.
    kit: the loaded drum kit's voices, so a kit drum's name is checked against the closed list (None: unchecked)."""
    if not isinstance(path, str) or _parts(path) is None:
        return "the path should be text like 'volume' or 'sounds.kick.pitch'", None
    if _has_bad_number(value):
        return "a number here should be a real number, not NaN or infinity", None
    parts = _parts(path)
    top = parts[0]
    if len(parts) == 1:
        if top == "volume":
            return _number_in(value, 0, 1, path)
        if top == "demo_lock":
            return (None, value) if isinstance(value, bool) else ("demo_lock should be true or false", None)
        if top in TEXT_KEYS:
            return (None, value) if isinstance(value, str) else ("%s should be text" % path, None)
    try:
        if top == "sounds":
            return _sound_value(project, path, parts, value, kit)
        if top == "pads":
            return _pad_value(project, path, parts, value)
        if top in CHECKERS or top in MAPPING_PATHS:
            return _section_value(project, top, path, parts, value)
    except (TypeError, ValueError, AttributeError, KeyError, IndexError) as e:
        return "%s is not a value that fits here (%s)" % (path, e), None
    return "no such setting: " + path, None
