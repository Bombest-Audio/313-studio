"""How long the plug-in add-ons hold the loop on a 313 Box with a beat playing (docs/addon-timing.md).

Plug the add-ons into the STEMMA QT port first. The box plays the starter beat twice: once with the add-ons idle,
once with every add-on read as often as it allows, and prints how late the steps were each time. In between it times
each add-on's own I2C step in microseconds. Needs pyserial. The tool restarts the box: unsaved changes are lost.
"""
import argparse
from pathlib import Path
import sys

import bench_audio
import box_check

HERE = Path(__file__).resolve().parent
BEAT_MS = 15000
TICK_SECONDS = 3            # how long to time each add-on's own step
REQUIRED = ("firmware", "addons", "idle_late_max_ms", "read_late_max_ms", "addon_steps", "addon_step_max_ms",
            "addon_pass_max_ms", "addon_waits")
TEXT = ("firmware", "addons")


def device_program(starter_text):
    payload = (HERE / "bench_audio_box.py").read_text(encoding="utf-8")
    extra = (HERE / "bench_addons_box.py").read_text(encoding="utf-8")
    return f"{payload}\n{extra}\nrun_addons({starter_text!r}, {BEAT_MS}, {TICK_SECONDS})\n"


def parse(printed):
    """The metrics in the order the box printed them, up to DONE 1. Other output is ignored."""
    found = {}
    for raw_line in printed.splitlines(keepends=True):
        if not raw_line.endswith("\n"):
            continue
        line = raw_line.rstrip("\r\n")
        if line == "DONE 1":
            missing = [name for name in REQUIRED if name not in found]
            if missing:
                raise ValueError("missing metrics: " + ", ".join(missing))
            return found
        fields = line.split(maxsplit=2)
        if len(fields) != 3 or fields[0] != "BENCH":
            continue
        _, name, value = fields
        if name in found:
            raise ValueError(f"duplicate metric: {name}")
        if name not in TEXT:
            try:
                value = int(value)
            except ValueError:
                try:
                    value = float(value)
                except ValueError:
                    raise ValueError(f"invalid metric: {name}") from None
        found[name] = value
    raise ValueError("the bench did not finish")


def table(results):
    width = max(len(name) for name in results)
    return "\n".join(f"{name:{width}}  {value}" for name, value in results.items())


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument("port", nargs="?", help="serial port (default: discover a single 313 Box)")
    options = parser.parse_args(argv)
    try:
        program = device_program(bench_audio.STARTER.read_text(encoding="utf-8"))
    except OSError as error:
        sys.exit(str(error))
    print("Restarting the box for the add-on bench. Unsaved changes on it will be lost.", flush=True)
    seconds = 2 * BEAT_MS / 1000 + 12 * TICK_SECONDS + 60
    try:
        with box_check.open_port(options.port or box_check.find_port()) as port:
            printed = box_check.check(port, program, runner="", pause=0.6, seconds=seconds)
    except OSError as error:
        sys.exit(f"Add-on bench serial error: {error}")
    try:
        results = parse(printed)
    except ValueError as error:
        sys.exit(f"{error}. What the box printed last:\n{printed[-800:]}")
    print(table(results))


if __name__ == "__main__":
    main()
