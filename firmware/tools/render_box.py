"""Hear a project without a box. Runs the real engine on the pretend box (firmware/sim), plays it from a list of moves,
and writes what the engine asked synthio to play as a WAV.

    python3 firmware/tools/render_box.py PROJECT.json MY_BOX.py OUT.wav                  one PLAY and eight seconds
    python3 firmware/tools/render_box.py PROJECT.json MY_BOX.py OUT.wav --moves FILE     your own moves

Moves, one per line. Pads are 1 to 16 and knobs are 1 to 3, as on the box. # starts a comment.

    key PLAY          press and let go of a key
    tap 13            press a pad for 0.08 s. "tap 13 0.4" holds it for 0.4 s
    down 14 / up 14   hold a pad, let it go
    step 1            wait until the beat plays this step (1 to 16)
    wait 1.5          wait this many seconds
    knob 1 0.2 0.9 1  turn a knob from 0.2 to 0.9 over 1 s
    repeat 2 ... end  do the lines between them this many times

It also prints how loud the result is and how many synthio channels it used (the box has 24).

This is a computer's version, not the box: synth notes, kit drums, drive, lo-fi, the echo and the effect send are here,
with synthio's block size, envelopes, LFOs, filters and limiter, and CircuitPython's own sums for the effects.
Recordings and the volume knob are not, and the speaker, the DAC and missed deadlines never are. Needs numpy and scipy
(firmware/tools/drumlab/requirements.txt).
"""
import math
import os
import sys
import wave

import numpy as np
from scipy.signal import butter, lfilter

FIRMWARE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, FIRMWARE)
sys.path.insert(0, os.path.join(FIRMWARE, "CIRCUITPY", "lib"))

from sim.simbox import SimBox  # noqa: E402
from box.mapping import dirt_settings  # noqa: E402

RATE = 22050
BLOCK = 256                 # SYNTHIO_MAX_DUR: envelopes, LFOs and filters move once per block
CHANNELS = 24               # CIRCUITPY_SYNTHIO_MAX_CHANNELS on this chip
KNEE = 28000                # synthio squeezes the sum of the notes above this
TOP_HZ = 9700               # sound.NOISE_TOP
BOOT = 1.7                  # seconds until the pretend box is past its boot text
TAIL = 2.5                  # seconds to let the last notes ring
DEFAULT_MOVES = "key PLAY\nwait 8\nkey PLAY"


# ---------- playing it ----------
class Recorder:
    """Every note the engine plays, with the times it starts and is let go. The engine changes a note's envelope and
    amplitude when it lets go, so the settings are copied at both moments. Also every change to the effects, as
    (time, all the effect settings from then on)."""

    def __init__(self, box):
        self.box = box
        self.notes = []
        self._open = {}
        hw = box.hw
        self.effects = [(box.now, dict(hw.echo, **hw.dirt))]
        self._watch(hw, "set_echo")
        self._watch(hw, "set_dirt")
        self._wrap(hw, "play_notes", lambda notes: self._play(notes, False))
        self._wrap(hw, "play_send", lambda notes: self._play(notes, True))
        self._wrap(hw, "release_notes", self._release)
        self._wrap(hw, "release_send", self._release)

    @staticmethod
    def _wrap(hw, name, first):
        then = getattr(hw, name)

        def call(notes):
            first(notes)
            then(notes)
        setattr(hw, name, call)

    def _watch(self, hw, name):
        then = getattr(hw, name)

        def call(**settings):
            then(**settings)
            self.effects.append((self.box.now, dict(hw.echo, **hw.dirt)))
        setattr(hw, name, call)

    def _play(self, notes, send):
        for n in notes:
            entry = {"hz": n.frequency, "start": self.box.now, "send": send, "on": dict(n.settings), "end": None,
                     "off": None, "releases": [], "note": n}
            self.notes.append(entry)
            self._open[id(n)] = entry

    def _release(self, notes):
        for n in notes:
            entry = self._open.get(id(n))
            if entry:
                entry["releases"].append((self.box.now, dict(n.settings)))
                entry["end"], entry["off"] = self.box.now, dict(n.settings)


def read_moves(text):
    """[(word, [numbers or a key name])], with repeats written out. Raises ValueError with the line number."""
    counts = {"key": (1, 1), "tap": (1, 2), "down": (1, 1), "up": (1, 1), "step": (1, 1), "wait": (1, 1),
              "knob": (4, 4)}
    out, start, times = [], None, 0
    for n, line in enumerate(text.split("\n"), 1):
        words = line.split("#")[0].split()
        if not words:
            continue
        word, args = words[0], words[1:]
        try:
            if word == "repeat":
                if start is not None or len(args) != 1:
                    raise ValueError
                start, times = len(out), int(args[0])
                if times < 1:
                    raise ValueError
            elif word == "end":
                if start is None or args:
                    raise ValueError
                out += out[start:] * (times - 1)
                start = None
            else:
                low, high = counts[word]
                if not low <= len(args) <= high:
                    raise ValueError
                if word == "key":
                    if args[0] not in ("SOUND", "PATTERN", "TEMPO", "STEP", "MUTE", "PLAY", "SHIFT", "LIVE"):
                        raise ValueError
                    out.append((word, args))
                else:
                    nums = [float(a) for a in args]
                    if not all(math.isfinite(a) for a in nums):
                        raise ValueError
                    if word in ("tap", "down", "up", "step") and not (nums[0].is_integer() and 1 <= nums[0] <= 16):
                        raise ValueError
                    if word == "knob" and not (nums[0].is_integer() and 1 <= nums[0] <= 3):
                        raise ValueError
                    if word == "wait" and nums[0] < 0 or word == "tap" and len(nums) > 1 and nums[1] < 0:
                        raise ValueError
                    if word == "knob" and nums[3] < 0:
                        raise ValueError
                    out.append((word, nums))
        except (KeyError, ValueError):
            raise ValueError("line %d is not a move: %s" % (n, line.strip()))
    if start is not None:
        raise ValueError("a repeat has no end")
    return out


def play(box, moves):
    hw = box.hw
    for word, args in moves:
        if word == "key":
            hw.press_key(args[0])
            box.run(0.03)
            hw.release_key(args[0])
        elif word == "tap":
            hw.press_pad(int(args[0]) - 1)
            box.run(args[1] if len(args) > 1 else 0.08)
            hw.release_pad(int(args[0]) - 1)
        elif word in ("down", "up"):
            (hw.press_pad if word == "down" else hw.release_pad)(int(args[0]) - 1)
            box.run(0.03)
        elif word == "wait":
            box.run(args[0])
        elif word == "step":
            left = box.engine.beat.step != int(args[0]) - 1
            for _ in range(1000):                        # ten seconds: longer than the slowest bar
                box.run(0.01)
                left = left or box.engine.beat.step != int(args[0]) - 1
                if left and box.engine.beat.step == int(args[0]) - 1:
                    break
            else:
                raise ValueError("step %d never came: is the beat playing?" % args[0])
        elif word == "knob":
            knob, a, b, seconds = args
            for i in range(20):
                hw.turn_knob(int(knob) - 1, a + (b - a) * i / 19)
                box.run(seconds / 20)


# ---------- synthio, one block at a time ----------
def value(x, block):
    """A number, or what an LFO gives at this block: LFO.c moves it before each read."""
    if x is None:
        return 0.0
    if isinstance(x, (int, float)):
        return float(x)
    s = x.settings
    table = s["waveform"]
    n = len(table)
    phase = (block + 1) * BLOCK / RATE * s.get("rate", 1) + s.get("phase_offset", 0)
    if s.get("once"):
        at = max(0.0, min(phase, 32767 / 32768)) * (n - 1)
        i = int(at)
        j = min(i + 1, n - 1)
    else:
        at = (phase % 1) * n
        i = int(at) % n
        j = (i + 1) % n
    f = at - int(at)
    level = (table[i] * (1 - f) + table[j] * f) / 32768
    return level * value(s.get("scale", 1), block) + value(s.get("offset", 0), block)


def coefficients(biquad, block):
    s = biquad.settings
    w = 2 * math.pi * min(max(value(s["frequency"], block), 1), TOP_HZ) / RATE
    alpha, c = math.sin(w) / (2 * s["Q"]), math.cos(w)
    mode = s.get("mode") or biquad.args[0]
    b = {"low_pass": ((1 - c) / 2, 1 - c, (1 - c) / 2), "high_pass": ((1 + c) / 2, -(1 + c), (1 + c) / 2),
         "band_pass": (alpha, 0.0, -alpha)}[mode]
    return [v / (1 + alpha) for v in b], [1.0, -2 * c / (1 + alpha), (1 - alpha) / (1 + alpha)]


def read_table(table, start, end, phase, step):
    """BLOCK samples of a looping table, and the phase after them."""
    p = phase + step * np.arange(1, BLOCK + 1)
    p = np.where(p < end, p, start + np.mod(p - start, end - start))
    return table[np.minimum(p.astype(int), len(table) - 1)], float(p[-1])


def note_audio(entry, length):
    """One note from its first sample until it is silent, or until `length` samples after the start of the recording."""
    on = entry["on"]
    releases = entry.get("releases", [])
    if not releases and entry["off"] is not None:
        releases = [(entry["end"], entry["off"])]
    table = np.array(on["waveform"], dtype=float)
    loop, end = on.get("waveform_loop_start", 0), min(on.get("waveform_loop_end", len(table)), len(table))
    ring = on.get("ring_waveform") if on.get("ring_frequency") else None
    ring = None if ring is None else np.array(ring, dtype=float)
    env = on["envelope"].settings
    release_blocks = [(max(1, int((t - entry["start"]) * RATE) // BLOCK), settings)
                      for t, settings in releases]
    level, rising, phase, ring_phase, state, out = 0.0, True, 0.0, 0.0, np.zeros(2), []
    let_go, off, fade_from, fall = None, None, 0, 0.0
    for k in range((length - int(entry["start"] * RATE)) // BLOCK + 1):
        for block, settings in release_blocks:
            if k == block:
                if settings["amplitude"] is not (off or on)["amplitude"]:
                    fade_from = block                                # sound.fade: a new LFO, which starts now
                let_go, off, ending = block, settings, settings["envelope"].settings
                # release_step in synthio/__init__.c: the time is for a fall from the sustain level (from the top if that
                # is 0), however loud the note is when it is let go
                fall = (ending.get("sustain_level", 1) or 1) * BLOCK / RATE / max(ending["release_time"], 1e-4)
        if let_go is not None:
            level -= fall
            amp = value(off["amplitude"], k - fade_from)
        else:
            if rising:
                attack = env.get("attack_time", 0)
                level = min(1.0, level + (BLOCK / RATE / attack if attack > 0 else 1.0))
                rising = level < 1
            else:
                sustain = env.get("sustain_level", 1)
                level = max(sustain, level - BLOCK / RATE / max(env.get("decay_time", 0), 1e-4) * (1 - sustain))
            amp = value(on["amplitude"], k)
        if level <= 0:
            break
        hz = entry["hz"] * 2 ** value(on.get("bend"), k)
        x, phase = read_table(table, loop, end, phase, hz * (end - loop) / RATE)
        if ring is not None:
            r, ring_phase = read_table(ring, 0, len(ring), ring_phase, on["ring_frequency"] * len(ring) / RATE)
            x = x * r / 32768
        if on.get("filter") is not None:
            b, a = coefficients(on["filter"], k)
            x, state = lfilter(b, a, x, zi=state)
        out.append(x * level * amp / 2)                              # a full-scale note is half of full scale
    return np.concatenate(out) if out else np.zeros(0)


def squeeze(x, voices=CHANNELS):
    """synthio_mix_down_sample, for a sum of this many voices."""
    scale = (0xFFFFFFF // (32768 * voices - KNEE)) / 65536          # SYNTHIO_MIX_DOWN_SCALE in synthio/__init__.h
    return np.where(x > KNEE, KNEE + (x - KNEE) * scale, np.where(x < -KNEE, -KNEE + (x + KNEE) * scale, x))


# ---------- the effects: drive, lo-fi, then the echo ----------
def dirty(x, drive, crush):
    """The two Distortion stages (Distortion.c): WAVESHAPE bends the wave, LOFI drops the lowest bits."""
    (drive, shape_on), (crush, crush_on) = dirt_settings(drive, crush)
    if shape_on:
        bend, x = 2 * drive / (1.0001 - drive), x / 32768
        x = np.trunc((1 + bend) * x / (1 + bend * np.abs(x)) * 32767)
    if crush_on:
        size = 1 << round(crush * 14)
        x = np.floor(x / size) * size
    return x


class Echo:
    """Echo.c, a block at a time. Its shortest delay is longer than a block, so a block never reads what it wrote."""

    def __init__(self):
        self.buffer = np.zeros(RATE // 2)
        self.length, self.at = len(self.buffer), 0

    def set_time(self, ms):
        length = min(max(int(RATE / 1000 * ms), 512), len(self.buffer))
        if length != self.length:
            self.length = length
            self.buffer[length:] = 0

    def block(self, x, mix, feedback):
        mix = 2 * mix
        if mix <= 0.01:                                              # off: the old echo stays in the buffer
            return x
        if self.at >= self.length:
            self.at = 0
        where = (self.at + np.arange(len(x))) % self.length
        echo = self.buffer[where]
        self.buffer[where] = squeeze(echo * feedback + x, 2)
        self.at = (self.at + len(x)) % self.length
        return squeeze(x * min(2 - mix, 1) + echo * min(mix, 1), 2)


def mix(notes, seconds, effects):
    """(the audio, the loudest sample before the limiter, the most channels used at once)"""
    n = (int(seconds * RATE) // BLOCK + 1) * BLOCK
    dry, send = np.zeros(n), np.zeros(n)
    busy = [np.zeros(n + 1), np.zeros(n + 1)]
    for entry in notes:
        at = int(entry["start"] * RATE)
        x = note_audio(entry, n)[:n - at]
        (send if entry["send"] else dry)[at:at + len(x)] += x
        track = busy[int(entry["send"])]
        track[at] += 1
        track[at + len(x)] -= 1
    peak = float(np.abs(dry).max())
    out, dry, send, main, extra, change = np.zeros(n), squeeze(dry), squeeze(send), Echo(), Echo(), 0
    for i in range(0, n, BLOCK):
        while change + 1 < len(effects) and effects[change + 1][0] * RATE <= i:
            change += 1
        now, part = effects[change][1], slice(i, i + BLOCK)
        main.set_time(now["time_ms"])
        extra.set_time(now["time_ms"])
        out[part] = main.block(dirty(dry[part], now["drive"], now["crush"]), now["mix"], now["feedback"])
        out[part] += extra.block(send[part], 1, now["feedback"])     # the send plays only its echoes
    return out, peak, max(int(np.cumsum(track).max()) for track in busy)


def limit_notes(notes, seconds, problems):
    """Keep the notes synthio can admit to its two independent 24-channel synths."""
    accepted, ends = [], [[], []]
    for entry in sorted(notes, key=lambda e: e["start"]):
        group = int(entry["send"])
        at = entry["start"]
        ends[group] = [end for end in ends[group] if end > at]
        if len(ends[group]) >= CHANNELS:
            problems.append("synthio %s has %d channels busy; skipped a note" %
                ("send" if group else "main", CHANNELS))
            continue
        duration = len(note_audio(entry, int(seconds * RATE) + BLOCK)) / RATE
        ends[group].append(at + duration)
        accepted.append(entry)
    return accepted


def render(project_text, code, moves=DEFAULT_MOVES):
    """{"audio", "peak", "channels", "problems"}. problems: what the box or the team code complained about."""
    moves = read_moves(moves)
    box = SimBox(project_text=project_text, my_box_text=code)
    try:
        box.run(BOOT)
        recorder, start = Recorder(box), box.now
        play(box, moves)
        box.run(TAIL)
        problems = [str(m["err"]) for m in box.link.messages("err")]
        problems += [m["log"] for m in box.link.messages("log") if m["log"].startswith("project: ")]
        accepted = limit_notes(recorder.notes, box.now, problems)
        audio, peak, channels = mix(accepted, box.now, recorder.effects)
        return {"audio": audio[int(start * RATE):], "peak": peak, "channels": channels, "problems": problems}
    finally:
        box.close()


def db(x):
    return 20 * math.log10(max(x, 1e-6) / 32768)


def rms_db(audio):
    return db(math.sqrt(float(np.mean(audio ** 2))))


def small_speaker(audio, hz=150):
    """Roughly what a small speaker plays: nothing much under `hz`."""
    b, a = butter(2, hz / (RATE / 2), "high")
    return lfilter(b, a, audio)


def write_wav(path, audio):
    """Scale the whole recording to fit, then write 16-bit samples."""
    gain = min(2.0, 29000 / max(float(np.abs(audio).max()), 1.0))
    if gain < 1:
        print("turned WAV down %.1f dB" % (-20 * math.log10(gain)))
    with open(path, "wb") as raw, wave.open(raw, "wb") as f:
        f.setparams((1, 2, RATE, 0, "NONE", ""))
        f.writeframes(np.clip(audio * gain, -32768, 32767).astype("<i2").tobytes())


def main(args):
    if len(args) not in (3, 5) or (len(args) == 5 and args[3] != "--moves"):
        print(__doc__)
        return 2
    texts = []
    try:
        for path in args[:2] + args[4:]:
            with open(path) as f:
                texts.append(f.read())
        out = render(*texts)
        if any(p.startswith("project: ") for p in out["problems"]):
            raise ValueError("; ".join(out["problems"]))
        write_wav(args[2], out["audio"])
    except (ValueError, OSError) as e:
        print("not rendered: %s" % e)
        return 1
    print("%s: %.0f s, rms %.1f dBFS, above 150 Hz %.1f, peak %.1f before the limiter, %d of %d channels"
          % (args[2], len(out["audio"]) / RATE, rms_db(out["audio"]), rms_db(small_speaker(out["audio"])),
             db(out["peak"]), out["channels"], CHANNELS))
    for text in out["problems"]:
        print(text)
    return 1 if out["problems"] else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
