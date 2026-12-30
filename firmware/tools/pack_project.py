"""Pack a project.json and its my_box.py into one .313.json file that 313 Studio can import (Box page, Import project
file). The file is the one Studio's own Export writes: docs/project-format.md, "Project file".

    python3 firmware/tools/pack_project.py PROJECT.json MY_BOX.py OUT.313.json

If the code has a line that starts with KEY = "...", that line is set to the key in the project's "music" section. So
one my_box.py can go with several projects in different keys.
"""
import json
import os
import re
import sys

CIRCUITPY = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "CIRCUITPY")
sys.path.insert(0, os.path.join(CIRCUITPY, "lib"))

from box import kit as kitmod, project as projectmod, voicing  # noqa: E402

KIT = os.path.join(CIRCUITPY, "sounds", "kit", "kit.json")
KEY_LINE = re.compile(r'^KEY = "[^"]*"', re.M)


def code_in_key(code, project):
    """The code with its KEY line set to the project's key. Code with no KEY line, or a project with no music
    section, comes back as it is."""
    if not project.get("music"):
        return code
    key = voicing.key_text(projectmod.check_music(project["music"], []))
    return KEY_LINE.sub('KEY = "%s"' % key, code, count=1)


def pack(project_text, code):
    """The text of the .313.json file. Raises ValueError if the box would have to repair the project."""
    with open(KIT) as f:
        voices = kitmod.parse(f.read())["voices"]
    project, errors = projectmod.load(project_text, voices)
    if errors:
        raise ValueError("; ".join(errors))
    raw = json.loads(project_text)
    if not isinstance(project["name"], str) or not isinstance(project["personality"], str):
        raise ValueError("project name and personality must be text")
    if any(sound is None for sound in raw.get("sounds", {}).values()):
        raise ValueError("sounds must contain sound settings, not null")
    clips = sorted(name for name, s in project["sounds"].items() if s.get("wave") == "clip")
    if clips:
        raise ValueError("this tool can't pack recordings (%s). Use Export in 313 Studio" % ", ".join(clips))
    return json.dumps({"kind": "313-studio-project", "version": 1, "project": project,
                       "code": code_in_key(code, raw if not raw.get("music") else project), "aiLog": [], "clips": {}}, indent=1, allow_nan=False) + "\n"


def main(args):
    if len(args) != 3:
        print(__doc__)
        return 2
    texts = []
    try:
        for path in args[:2]:
            with open(path) as f:
                texts.append(f.read())
        out = pack(*texts)
        with open(args[2], "w") as f:
            f.write(out)
    except (ValueError, OSError) as e:
        print("not packed: %s" % e)
        return 1
    print("wrote %s" % args[2])
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
