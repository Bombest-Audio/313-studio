"""Run the box checks on a real 313 Box plugged into this computer.

    python3 firmware/tools/box_check.py                      # finds the box by its USB name, "313 Box"
    python3 firmware/tools/box_check.py /dev/cu.usbmodem1201
    python3 firmware/tools/box_check.py --hands              # the part that needs a person: see below

It stops the engine on the box, starts a fresh one from the REPL, and drives it with the presses in
box_check_steps.py: a chain made with PATTERN, a roll with LIVE, tap and hold, MIDI from pads and knobs, an effect
send. Everything is real except the switches: the presses are put in where the hardware hands them to the engine.
So it proves the box's code on the box's own clock, screen, audio path and USB. It does not prove that pad 7 is
soldered. That is what --hands is for: it asks you to press each pad and key and turn each knob, one at a time, and
checks the box saw that one and nothing else (box_hands_steps.py). About two minutes. Presses are only watched, not
acted on.

The MIDI checks pass only if the box's USB MIDI took the messages, which needs a computer on the other end of the
cable (this one). To see them arrive as well, listen while it runs:  receivemidi dev "<the box's MIDI port>"

Use it on a bench box, not on one a team is working on: it stops the box's program and restarts it, so any beat or
setting changed on the box since the last save (SHIFT + PLAY, or Save to box in the app) is lost.

Needs pyserial (pip install pyserial). The box restarts by itself at the end, also when something goes wrong.
"""
import os
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
CTRL_A, CTRL_B, CTRL_C, CTRL_D = b"\x01", b"\x02", b"\x03", b"\x04"

# What runs on the box after the steps file: start the engine, give the steps a `go` that runs the real loop on the
# real clock, and print one line per result for this program to read back.
RUNNER = r'''
from box.engine import Engine
try:
    _e = Engine()
except ValueError as _err:
    # "GP8 in use": an engine from an earlier run is still holding the pins in this REPL. Stopping the box's own
    # program frees them, so this only happens after a run that was cut off. A restart clears it.
    print("STUCK", _err)
    raise
if _e.boot.playing:
    _e._boot_end()
def _go(ms, each=None):
    start = _e.clock()
    while _e.clock() - start < ms:
        _e.tick(_e.clock())
        if each:
            each()
_results = run(_e, _go)
for _ok, _name, _got, _want in _results:
    print("RESULT", "PASS" if _ok else "FAIL", "|", _name, "|", repr(_got), "|", repr(_want))
print("DONE", len(_results))
'''


# The hands check takes a third thing, `say`: each line it prints with ASK is shown to the person as it arrives.
HANDS_RUNNER = RUNNER.replace("_results = run(_e, _go)", "_results = run(_e, _go, lambda text: print('ASK', text))")

BOX_NAME = "313 Box"                # the USB product name boot.py gives the box


def pick_port(devices):
    """The serial port of the box, from (port, USB product name) pairs for everything plugged in.
    The tool stops and restarts whatever it talks to, so it never guesses: it takes a port by itself only when
    exactly one device says it is a 313 Box. Anything else, name the port yourself."""
    boxes = [port for port, product in devices if product == BOX_NAME]
    if len(boxes) == 1:
        return boxes[0]
    if not boxes:
        sys.exit("No 313 Box found on USB. Plug it in, or if this board has no USB name yet, give its serial "
                 "port: box_check.py /dev/cu.usbmodem1201")
    sys.exit("More than one 313 Box is plugged in:\n  %s\nSay which: box_check.py <port>" % "\n  ".join(boxes))


def find_port():
    from serial.tools import list_ports     # pyserial
    return pick_port([(p.device, p.product) for p in list_ports.comports()])


def read_results(printed, expected=None):
    """The checks' results from what the box printed, as (PASS or FAIL, what, got, wanted).
    The box ends with "DONE <how many>". Serial text can lose a line, so a run counts only if that many different
    results were seen. Anything less raises ValueError: a pass has to mean every check was seen to pass.
    expected: the names of the checks this tool wants. Then the box does not get to say how many make a pass:
    a box that skipped one fails here, even if it reported the rest."""
    results, count = [], None
    for line in printed.splitlines():
        if line.startswith("RESULT "):
            parts = line[len("RESULT "):].split(" | ")
            if len(parts) == 4:
                results.append(tuple(parts))
        elif line.startswith("DONE "):
            count = int(line.split()[1])
    if count is None:
        raise ValueError("the checks did not finish")
    names = [name for _verdict, name, _got, _want in results]
    if count == 0:
        raise ValueError("the box ran no checks")
    if len(results) != count or len(set(names)) != count:
        raise ValueError("the box ran %d checks but %d results came back" % (count, len(set(names))))
    if expected is not None and sorted(names) != sorted(expected):
        missing = [name for name in expected if name not in names]
        raise ValueError("the box did not run every check: missing %s" % (", ".join(missing) or "none, but others ran"))
    return results


def open_port(port):
    import serial                       # pyserial. Imported here so the rest of this file loads without it
    return serial.Serial(port, 115200, timeout=0.2, write_timeout=5)


def raw_repl(box, pause=0.6):
    """Stop whatever the box is running and get its raw REPL: the mode that takes a whole program at once.
    Returns False if the box does not answer."""
    box.write(CTRL_C + CTRL_C)
    time.sleep(pause)
    box.write(b"\r\n")                  # after Ctrl-C the box waits for a key before it shows the REPL
    time.sleep(pause)
    box.write(CTRL_A)
    time.sleep(pause)
    if b"raw REPL" not in box.read(4096):
        return False
    box.reset_input_buffer()
    return True


MOST_OUTPUT = 1000000               # bytes: far more than any run prints. Past this the program is stuck in a loop


def run_on_box(box, code, seconds, on_line=None, quiet=False, most=None):
    """Send a program, let it run, and return what it printed. on_line(text) is called for each whole line as it
    arrives, so a person can be told what to press while the program is still running.
    seconds: how long to wait for the end. With quiet=True it is how long the box may go without moving the check
    on: a person can take a long time over many asks, and each new ask or result is a line. Other output (a log
    line printed again and again) does not count. most: with quiet=True, the longest the whole run may take."""
    box.write(code.encode() + CTRL_D)
    out = b""
    told = 0                                # how much of `out` has been read line by line
    ok_seen = False
    start = time.monotonic()
    end = start + seconds
    finished = False
    while not finished and time.monotonic() < end and len(out) < MOST_OUTPUT:
        if most is not None and time.monotonic() - start > most:
            break
        out += box.read(4096)
        if not ok_seen and len(out) >= 2:   # the raw REPL's "got it" comes first, with no line break after it
            ok_seen = True
            if out.startswith(b"OK"):
                out = out[2:]
        while b"\n" in out[told:]:
            line, _, _rest = out[told:].partition(b"\n")
            told += len(line) + 1
            text = line.decode(errors="replace").strip().lstrip("\x04")
            marker, _, count = text.partition(" ")
            done = marker == "DONE" and count.isascii() and count.isdecimal()
            if done or text.startswith("Traceback (most recent call last):"):
                finished = True
            if quiet and text.startswith(("ASK ", "RESULT ")):
                end = time.monotonic() + seconds     # the check moved on: wait for the next step
            if on_line:
                on_line(text)
    out += box.read(4096)
    return out.decode(errors="replace")


def restart(box, pause=0.5):
    """Put the box back to running its own engine, whatever state the checks left it in.
    If a check hung, its program is still running, and the box only obeys a restart at the REPL. So: stop the
    program (Ctrl-C), press a key to get the REPL, leave raw mode (Ctrl-B), then restart (Ctrl-D)."""
    box.write(CTRL_C + CTRL_C)
    time.sleep(pause)
    box.write(b"\r\n")
    time.sleep(pause)
    box.write(CTRL_B)
    box.write(CTRL_D)


def check(box, steps, pause=0.5, seconds=90, runner=RUNNER, on_line=None, quiet=False, most=None):
    """Run the steps on the box and return what it printed. However this ends, the box is restarted: its own
    program was stopped at the very first step, before the tool knew whether anything else would work."""
    try:
        if not raw_repl(box, pause):
            sys.exit("The box did not give its REPL. Is another program (313 Studio?) holding the port?")
        return run_on_box(box, steps + runner, seconds, on_line, quiet, most)
    finally:
        restart(box, pause)


def for_the_person(line):
    """What to show the person for a line the box printed: a sentence for an ASK, nothing for anything else."""
    if not line.startswith("ASK "):
        return None
    import box_hands_steps
    return box_hands_steps.describe(line[len("ASK "):])


def arguments(argv):
    """(hands check?, port or None) from the command line."""
    rest = [a for a in argv if a != "--hands"]
    return "--hands" in argv, (rest[0] if rest else None)


def main():
    hands, port = arguments(sys.argv[1:])
    port = port or find_port()
    with open(os.path.join(HERE, "box_hands_steps.py" if hands else "box_check_steps.py")) as f:
        steps = f.read()

    def expected():
        """The hands check's names come from the tool's own copy of the steps, not from what the box says."""
        if not hands:
            return None
        import box_hands_steps
        return box_hands_steps.expected()
    print("This restarts the box: anything on it not saved with SHIFT + PLAY is lost.")
    if hands:
        print("Hands check on %s. Do what each line says. The box's screen says it too. 15 seconds for each." % port)

        def tell(line):
            sentence = for_the_person(line)
            if sentence:
                print("  " + sentence, flush=True)
        # Each ask prints a line and waits at most 15 s for a press and 15 s for the release, so a box that has
        # not moved on in a minute has stopped. About 35 asks of half a minute each: no run needs half an hour.
        printed = check(open_port(port), steps, seconds=60, runner=HANDS_RUNNER, on_line=tell, quiet=True,
                        most=1800)
    else:
        print("Checking the box on %s (about half a minute)." % port)
        printed = check(open_port(port), steps)
    if "STUCK" in printed:
        sys.exit("The box is still holding its pins from an earlier run. Unplug it, plug it back in, and run again.")
    try:
        results = read_results(printed, expected())
    except ValueError as problem:
        print(printed[-1500:])
        sys.exit("Not a result to trust: %s. What the box printed is above." % problem)
    for verdict, name, got, want in results:
        print("%s  %s" % (verdict, name) + ("" if verdict == "PASS" else "   got %s, wanted %s" % (got, want)))
    failed = [r for r in results if r[0] != "PASS"]
    print("%d checks, %d failed" % (len(results), len(failed)))
    sys.exit(1 if failed else 0)


if __name__ == "__main__":
    main()
