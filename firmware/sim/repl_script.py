# Runs the file-saving scripts that the app sends through the raw REPL (app/src/serial/rawRepl.ts), and nothing else.
# It does NOT run arbitrary Python: every line must match one of the exact shapes below, so a web page that reaches the
# simulator's port cannot make it execute code. Files can only be touched inside the pretend disk folder.
import binascii
import os
import re

TRY_BLOCK_LINES = 4      # try:, the call, except OSError:, pass. Must match the scripts in app/src/serial/rawRepl.ts
SHORT_NAME = 40         # how much of a refused line to show in the error
STRING = r'"((?:[^"\\]|\\.)*)"'
IMPORT = re.compile(r"^import os, binascii$")
OPEN = re.compile(r"^_f = open\(" + STRING + r', "wb"\)$')
WRITE = re.compile(r'^_f\.write\(binascii\.a2b_base64\("([A-Za-z0-9+/=]*)"\)\)$')
CLOSE = re.compile(r"^_f\.close\(\)$")
STAT = re.compile(r"^_n = os\.stat\(" + STRING + r"\)\[6\]$")
ASSERT = re.compile(r'^assert _n == (\d+), "size mismatch %d" % _n$')
RENAME = re.compile(r"^os\.rename\(" + STRING + r", " + STRING + r"\)$")
SAVED = re.compile(r'^print\("saved", _n\)$')
TRY_MKDIR = re.compile(r"^try:\n    os\.mkdir\(" + STRING + r"\)\nexcept OSError:\n    pass$")
TRY_REMOVE = re.compile(r"^try:\n    os\.remove\(" + STRING + r"\)\nexcept OSError:\n    pass$")


class Refused(Exception):
    pass


class ScriptRunner:
    def __init__(self, root):
        self.root = os.path.realpath(root)
        self._file = None
        self._size = 0

    def _path(self, quoted):
        path = quoted.replace('\\"', '"')
        full = os.path.realpath(self.root + path)
        if not path.startswith("/") or (full != self.root and not full.startswith(self.root + os.sep)):
            raise Refused("path outside the box disk: " + path)
        return full

    def run(self, code):
        """Returns (stdout, error_text). Statements run in order; the first failure stops the script."""
        out = []
        try:
            for statement in self._statements(code):
                self._do(statement, out)
        except Refused as e:
            return "".join(out), "SyntaxError: the simulator only runs the app's save scripts (%s)\n" % e
        except (OSError, AssertionError) as e:
            return "".join(out), "%s: %s\n" % (type(e).__name__, e)
        return "".join(out), ""

    @staticmethod
    def _statements(code):
        """Split a script into single lines and try/except blocks."""
        lines = code.split("\n")
        i = 0
        while i < len(lines):
            if lines[i].startswith("try:"):
                yield "\n".join(lines[i:i + TRY_BLOCK_LINES])
                i += TRY_BLOCK_LINES
            else:
                if lines[i].strip():
                    yield lines[i]
                i += 1

    def _do(self, statement, out):
        for pattern, handler in self._handlers:
            match = pattern.match(statement)
            if match:
                handler(match, out)
                return
        raise Refused(statement.split("\n")[0][:SHORT_NAME])

    @property
    def _handlers(self):
        return (
            (IMPORT, lambda m, out: None),
            (TRY_MKDIR, lambda m, out: self._try_call(os.mkdir, m.group(1))),
            (TRY_REMOVE, lambda m, out: self._try_call(os.remove, m.group(1))),
            (OPEN, self._open),
            (WRITE, self._write),
            (CLOSE, self._close),
            (STAT, self._stat),
            (ASSERT, self._assert_size),
            (RENAME, lambda m, out: os.rename(self._path(m.group(1)), self._path(m.group(2)))),
            (SAVED, lambda m, out: out.append("saved %d\n" % self._size)),
        )

    def _try_call(self, function, quoted_path):
        """The app wraps mkdir and remove in try/except OSError, so a failure is fine."""
        try:
            function(self._path(quoted_path))
        except OSError:
            pass

    def _open(self, match, out):
        self._file = open(self._path(match.group(1)), "wb")

    def _write(self, match, out):
        self._need_file().write(binascii.a2b_base64(match.group(1)))

    def _close(self, match, out):
        self._need_file().close()
        self._file = None

    def _stat(self, match, out):
        self._size = os.stat(self._path(match.group(1))).st_size

    def _assert_size(self, match, out):
        if self._size != int(match.group(1)):
            raise AssertionError("size mismatch %d" % self._size)

    def _need_file(self):
        if self._file is None:
            raise Refused("no file is open")
        return self._file
