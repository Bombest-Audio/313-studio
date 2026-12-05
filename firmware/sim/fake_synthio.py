# Stand-in for CircuitPython's synthio, so lib/box/sound.py can build notes on a computer.
# Every class remembers what it was given, so tests can look at it. Each one takes only the keyword names the real
# class takes (shared-bindings/synthio in the fork), so a misspelt setting fails here as it would on the box.
# dds_samples() replays synthio's table reading for one note (shared-module/synthio/__init__.c), so tests can check
# what a note's waveform and ring play without the board.
import array
import sys
import types


class Thing:
    KEYWORDS = ()             # the keyword names the real class takes
    POSITIONAL = 0            # how many settings it takes by position

    def __init__(self, *args, **settings):
        if len(args) > self.POSITIONAL:
            raise TypeError("%s takes %d settings by position" % (type(self).__name__, self.POSITIONAL))
        for key in settings:
            if key not in self.KEYWORDS:
                raise TypeError("%s has no setting called %s" % (type(self).__name__, key))
        self.args = args
        self.settings = settings


def _check_table(owner, name, table):
    """The real synthio takes waveforms of typecode 'h' only, 2 to 16,384 samples: an array('h'), or a memoryview of
    one (a slice of the kit's pool, checked on the box)."""
    if table is None:
        return
    is_h = (isinstance(table, array.array) and table.typecode == "h") or \
        (isinstance(table, memoryview) and table.format == "h")
    if not is_h:
        raise TypeError("%s.%s must be an array('h')" % (owner, name))
    if not 2 <= len(table) <= 16384:
        raise ValueError("%s.%s must hold 2 to 16384 samples" % (owner, name))


class Note(Thing):
    KEYWORDS = ("frequency", "panning", "amplitude", "bend", "waveform", "waveform_loop_start", "waveform_loop_end",
                "envelope", "filter", "ring_frequency", "ring_bend", "ring_waveform", "ring_waveform_loop_start",
                "ring_waveform_loop_end")
    POSITIONAL = 1

    def __init__(self, *args, **settings):
        super().__init__(*args, **settings)
        for name in ("waveform", "ring_waveform"):
            _check_table("Note", name, settings.get(name))

    @property
    def frequency(self):
        return self.args[0] if self.args else self.settings["frequency"]

    @property
    def amplitude(self):
        """Settable while the note plays, as on the box (sound.fade swaps in a falling LFO on release)."""
        return self.settings.get("amplitude", 1.0)

    @amplitude.setter
    def amplitude(self, value):
        self.settings["amplitude"] = value

    @property
    def envelope(self):
        """Settable while the note plays or releases, as on the box (sound.cut swaps in a 20 ms release)."""
        return self.settings.get("envelope")

    @envelope.setter
    def envelope(self, value):
        self.settings["envelope"] = value


class Envelope(Thing):
    KEYWORDS = ("attack_time", "decay_time", "release_time", "attack_level", "sustain_level")


class LFO(Thing):
    KEYWORDS = ("waveform", "rate", "scale", "offset", "phase_offset", "once", "interpolate")

    def __init__(self, *args, **settings):
        super().__init__(*args, **settings)
        _check_table("LFO", "waveform", settings.get("waveform"))

    def first_read(self, rate=22050, block=256):
        """The table position (0 to 1) a fresh once-LFO reads on its first block (LFO.c: it moves before it reads).
        Below 0 the real LFO would read before its table."""
        return self.settings.get("rate", 1.0) * block / rate + self.settings.get("phase_offset", 0.0)


class Biquad(Thing):
    KEYWORDS = ("mode", "frequency", "Q", "A")
    POSITIONAL = 4


class FilterMode:
    LOW_PASS = "low_pass"
    HIGH_PASS = "high_pass"
    BAND_PASS = "band_pass"
    NOTCH = "notch"


class Synthesizer(Thing):
    """No low_pass_filter method: that is the CircuitPython 10 behaviour, so sound.py takes the Biquad route."""
    KEYWORDS = ("sample_rate", "channel_count", "waveform", "envelope")


SHIFT = 16                    # SYNTHIO_FREQUENCY_SHIFT


def _dds_rate(hz, length, rate):
    """synthio_frequency_convert_scaled_to_dds, for a whole-number of Hz scaled by 2^16 (frequency_scaled)."""
    scaled = int(round(hz * (1 << SHIFT)))
    return (scaled * length + rate // 2) // rate


def dds_samples(note, count, rate=22050, accum=0, ring_accum=0):
    """The first `count` samples of a note's waveform times its ring, before filter and amplitude, read the way
    synthio_synth_sample_one_channel does (16.16 fixed point, loop points, the ring step limits). accum and
    ring_accum are the channel's phases when the note starts (the ring phase is never reset on a press)."""
    s = note.settings
    wave = s["waveform"]
    start = s.get("waveform_loop_start", 0)
    end = min(s.get("waveform_loop_end", len(wave)), len(wave))
    step = _dds_rate(note.frequency, end - start, rate)
    lim, offset = end << SHIFT, start << SHIFT
    if step > lim // 2:
        return [0] * count                        # beyond Nyquist: the note plays nothing
    out = []
    for _ in range(count):
        accum += step
        if accum >= lim:
            accum = accum - lim + offset
        out.append(wave[accum >> SHIFT])
    ring = s.get("ring_waveform")
    hz = s.get("ring_frequency", 0)
    if ring is None or not hz:
        return out
    rstart = s.get("ring_waveform_loop_start", 0)
    rend = min(s.get("ring_waveform_loop_end", len(ring)), len(ring))
    rstep = _dds_rate(hz, rend - rstart, rate)
    rlim, roffset = rend << SHIFT, rstart << SHIFT
    if rstep > rlim // 2 or rstep > lim // 2:     # the second test is the main table's limit (__init__.c:250)
        return out
    for i in range(count):
        ring_accum += rstep
        if ring_accum >= rlim:
            ring_accum = ring_accum - rlim + roffset
        out[i] = int(ring[ring_accum >> SHIFT] * out[i] / 32768)
    return out


def install():
    module = types.ModuleType("synthio")
    for cls in (Note, Envelope, LFO, Biquad, FilterMode, Synthesizer):
        setattr(module, cls.__name__, cls)
    sys.modules["synthio"] = module
