# Live link: tagged JSON lines over the USB serial console, shared with print() output and the REPL.
# Box -> app:  "@313 {...}\r\n"   App -> box: "@313 {...}\n"   Anything else is ordinary console text.
# Spec: docs/live-link.md. The pure part (encode, LineDecoder) is tested on CPython; poll() needs CircuitPython.
import json

TAG = "@313 "
MAX_LINE = 4096


def encode(msg):
    return TAG + json.dumps(msg)


class LineDecoder:
    """Feed raw text; get back decoded @313 messages. Non-tagged lines are ignored (they are echoes or noise)."""

    def __init__(self):
        self._buf = ""
        self.bad = 0

    def feed(self, text):
        out = []
        self._buf += text
        if len(self._buf) > MAX_LINE and "\n" not in self._buf:
            self._buf = ""          # runaway line: drop it
            self.bad += 1
            return out
        while "\n" in self._buf:
            line, self._buf = self._buf.split("\n", 1)
            line = line.strip()
            if not line.startswith(TAG):
                continue
            try:
                msg = json.loads(line[len(TAG):])
            except ValueError:
                self.bad += 1
                continue
            if isinstance(msg, dict):
                out.append(msg)
        return out


class Link:
    """CircuitPython side: non-blocking reads from the console, tagged writes."""

    def __init__(self):
        self.decoder = LineDecoder()
        self.watching = False      # app asked for the sensor stream
        try:
            import supervisor
            import sys
            self._supervisor = supervisor
            self._stdin = sys.stdin
        except ImportError:        # CPython tests
            self._supervisor = None
            self._stdin = None

    def poll(self):
        if self._supervisor is None:
            return []
        n = self._supervisor.runtime.serial_bytes_available
        if not n:
            return []
        return self.decoder.feed(self._stdin.read(n))

    def send(self, msg):
        print(encode(msg))

    def event(self, kind, **fields):
        fields["ev"] = kind
        self.send(fields)
