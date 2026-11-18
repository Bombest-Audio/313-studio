# The USB serial port of a pretend box, as text in and text out. Speaks what the real one speaks:
#   live link lines ("@313 {json}", plus {"hand": ...} for pressing pads, keys and knobs), and CircuitPython's raw REPL for saving files (Ctrl-C, Ctrl-A, code + Ctrl-D, Ctrl-B).
# The app's Web Serial code can be pointed at this through sim/serve.py.
from . import simbox  # noqa: F401  (puts the engine's lib folder on the path)
from box.link import LineDecoder, encode  # noqa: E402

from .repl_script import ScriptRunner  # noqa: E402

CTRL_A, CTRL_B, CTRL_C, CTRL_D = "\x01", "\x02", "\x03", "\x04"


class SimSerial:
    def __init__(self, simbox):
        self.box = simbox
        self.mode = "live"             # live | repl | raw
        self._decoder = LineDecoder()
        self._sent = 0                 # how many link messages are already written out
        self._screen = None            # the last screen picture written out
        self._out = []
        self._scripts = ScriptRunner(simbox.root)
        self._emit_new_messages()

    # ----- the app writes -----
    def write(self, text):
        if self.mode == "live":
            self._write_live(text)
        else:
            self._write_repl(text)

    def _write_live(self, text):
        if text == CTRL_C + CTRL_C:
            self.mode = "repl"
            self._out.append("\r\nKeyboardInterrupt:\r\nPress any key to enter the REPL. Use CTRL-D to reload.\r\n")
            return
        for command in self._decoder.feed(text):
            if "hand" in command:                 # the app's picture of the box being pressed; the real box never gets these
                self.box.hand(command["hand"])
            else:
                self.box.link.command(command)

    def _write_repl(self, text):
        if text == "\r":
            self._out.append(">>> ")
        elif text == CTRL_A:
            self.mode = "raw"
            self._scripts = ScriptRunner(self.box.root)
            self._out.append("\r\nraw REPL; CTRL-B to exit\r\n>")
        elif text == CTRL_B:
            self.mode = "repl"
            self._out.append("\r\n>>> ")
        elif text == CTRL_D and self.mode == "repl":
            self._reboot()
        elif text == CTRL_D:
            self._out.append("OK\x04\x04>")                      # raw REPL with no code: nothing to run
        elif text.endswith(CTRL_D) and self.mode == "raw":
            self._run_raw(text[:-1])

    def _reboot(self):
        self.mode = "live"
        self._out.append("soft reboot\r\n")
        self.box.reboot()
        self._sent = 0
        self._screen = None
        self._emit_new_messages()

    def _run_raw(self, code):
        stdout, error = self._scripts.run(code)
        self._out.append("OK" + stdout.replace("\n", "\r\n") + CTRL_D + error.replace("\n", "\r\n") + CTRL_D + ">")

    # ----- the app reads -----
    def tick(self, seconds):
        """Let the box run (only in live mode: the engine is stopped while the REPL is open)."""
        if self.mode == "live":
            self.box.run(seconds)
            self._emit_new_messages()

    def _emit_new_messages(self):
        sent = self.box.link.sent
        for msg in sent[self._sent:]:
            self._out.append(encode(msg) + "\r\n")
        self._sent = len(sent)
        screen = self.box.display.snapshot()      # the OLED is not a real live-link message: only the pretend box sends it
        if screen != self._screen:
            self._screen = screen
            self._out.append(encode({"screen": screen}) + "\r\n")

    def read(self):
        text, self._out = "".join(self._out), []
        return text
