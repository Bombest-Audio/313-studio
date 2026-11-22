"""Compare audio performance on a 313 Box using a fresh copy of the starter project.

The research firmware (firmware/cpfork) can count DMA refill recoveries. Stock firmware reports -1.
Needs pyserial. Use a bench box and leave the controls alone while it runs.
The tool restarts the box. Any unsaved project changes on it are lost.
"""
import argparse
import hashlib
import json
import math
import os
from pathlib import Path
import sys
from tempfile import NamedTemporaryFile

import box_check

HERE = Path(__file__).resolve().parent
STARTER = HERE.parent / "CIRCUITPY" / "project.json"
BEAT_MS = 15000
METHOD = 2
RECOVERIES = "dma_refill_recoveries"

ROWS = [
    ("firmware", "Firmware"),
    ("cpu_mhz", "CPU clock, MHz"),
    ("mix_buffer_bytes", "Mixer buffer, bytes total"),
    ("work_quiet_ms", "Python workload with audio stopped, ms"),
    ("work_playing_ms", "Python workload with audio playing, ms"),
    ("audio_cost_pct", "Audio path overhead for the test notes, %"),
    ("mem_free", "Free memory, bytes"),
    ("gc_ms", "One garbage collection, ms"),
    ("steps", "Beat steps measured"),
    ("late_p50_ms", "Step dispatch late, 50th percentile, ms"),
    ("late_p95_ms", "Step dispatch late, 95th percentile, ms"),
    ("late_max_ms", "Step dispatch late, worst, ms"),
    ("late_over_20ms", "Steps over 20 ms late"),
    ("passes", "Loop passes measured"),
    ("passes_over_30ms", "Loop passes over 30 ms"),
    ("worst_pass_ms", "Worst loop pass, ms"),
    ("screen_sends", "Screen refreshes measured"),
    ("screen_p95_ms", "Screen refresh, 95th percentile, ms"),
    ("screen_max_ms", "Screen refresh, worst, ms"),
    ("engine_gcs", "Engine garbage collections"),
    ("engine_gc_max_ms", "Engine garbage collection, worst, ms"),
    (RECOVERIES, "DMA refill recoveries during the beat (-1: unavailable)"),
]


def validate_metrics(results):
    if not isinstance(results, dict):
        raise ValueError("expected a JSON object of benchmark metrics")
    for name, _ in ROWS:
        value = results.get(name)
        if name == "firmware":
            valid = isinstance(value, str) and bool(value.strip())
        elif name == RECOVERIES:
            valid = type(value) is int and -1 <= value <= 0xFFFFFFFF
        else:
            valid = type(value) is int or (type(value) is float and math.isfinite(value))
        if not valid:
            raise ValueError(f"missing or invalid metric: {name}")
    return results


def parse(printed):
    """Read one complete benchmark reply, ignoring unrelated engine output."""
    found = {}
    for raw_line in printed.splitlines(keepends=True):
        if not raw_line.endswith("\n"):
            continue
        line = raw_line.rstrip("\r\n")
        if line == "DONE 1":
            return validate_metrics(found)
        fields = line.split(maxsplit=2)
        if len(fields) != 3 or not line.startswith("BENCH "):
            continue
        _, name, value = fields
        if name in found:
            raise ValueError(f"duplicate metric: {name}")
        if name != "firmware":
            try:
                value = int(value)
            except ValueError:
                try:
                    value = float(value)
                except ValueError:
                    raise ValueError(f"invalid metric: {name}") from None
        found[name] = value
    raise ValueError("the bench did not finish")


def table(results, before=None):
    """Print this run, with an earlier run alongside it when requested."""
    width = max(len(label) for _, label in ROWS)
    lines = []
    if before is not None:
        before_width = max(len("before"), *(len(str(before[name])) for name, _ in ROWS))
        now_width = max(len("now"), *(len(str(results[name])) for name, _ in ROWS))
        lines.append(f"{'':{width}}  {'before':>{before_width}}  {'now':>{now_width}}")
    for name, label in ROWS:
        now = results[name]
        if before is None:
            lines.append(f"{label:{width}}  {now}")
        else:
            lines.append(f"{label:{width}}  {before[name]:>{before_width}}  {now:>{now_width}}")
    return "\n".join(lines)


def arguments(argv):
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument("port", nargs="?", help="serial port (default: discover a single 313 Box)")
    parser.add_argument("--json", type=Path, metavar="FILE", help="save this run as JSON")
    parser.add_argument("--compare", type=Path, metavar="FILE", help="compare with a saved run")
    return parser.parse_args(argv)


def device_program(starter_text):
    payload = (HERE / "bench_audio_box.py").read_text(encoding="utf-8")
    return f"{payload}\nrun({starter_text!r}, {BEAT_MS})\n"


def save_report(path, results):
    # Replace a previous baseline only after the new report has been written successfully.
    with NamedTemporaryFile(mode="w", dir=path.parent, encoding="utf-8", delete=False) as output:
        temporary = Path(output.name)
        try:
            json.dump(results, output, indent=2, sort_keys=True, allow_nan=False)
            output.write("\n")
            output.close()
            os.replace(temporary, path)
        finally:
            temporary.unlink(missing_ok=True)


def main(argv=None):
    options = arguments(argv)
    before = None
    try:
        starter_text = STARTER.read_text(encoding="utf-8")
        starter_id = hashlib.sha256(starter_text.encode()).hexdigest()
        if options.compare:
            before = json.loads(options.compare.read_text(encoding="utf-8"))
            if (not isinstance(before, dict) or before.get("method") not in (METHOD, 3)
                    or before.get("starter_sha256") != starter_id):
                raise ValueError("baseline uses a different benchmark method or starter project. Record a fresh baseline.")
            # The original method 2 report lacked the counter. Method 3 counted raw restarts.
            before.setdefault(RECOVERIES, -1)
            validate_metrics(before)
        if options.json and (not options.json.parent.is_dir() or options.json.is_dir()):
            raise ValueError(f"invalid report path: {options.json}")
        program = device_program(starter_text)
    except (OSError, ValueError) as error:
        sys.exit(str(error))

    print("Restarting the box for the audio bench. Unsaved changes on it will be lost.", flush=True)
    try:
        with box_check.open_port(options.port or box_check.find_port()) as port:
            printed = box_check.check(port, program, runner="", pause=0.6, seconds=BEAT_MS / 1000 + 40)
    except OSError as error:
        sys.exit(f"Audio bench serial error: {error}")
    try:
        results = parse(printed)
    except ValueError as error:
        sys.exit(f"{error}. What the box printed last:\n{printed[-800:]}")
    results.update(method=METHOD, starter_sha256=starter_id)
    print(table(results, before))
    if options.json:
        try:
            save_report(options.json, results)
        except OSError as error:
            sys.exit(f"Could not save the benchmark report: {error}")
        print("saved", options.json)


if __name__ == "__main__":
    main()
