"""Audio benchmark payload. bench_audio.py supplies the starter project and runs this on the box."""
import gc
import os
import time

import microcontroller
import synthio
from box import engine, hooks, hw, project
from box.link import Link


def say(name, value):
    print("BENCH", name, value)


def work_ms():
    start = time.monotonic_ns()
    counter = 0
    for _ in range(60000):
        counter += 1
    return (time.monotonic_ns() - start) / 1000000


def average_work_ms():
    return sum(work_ms() for _ in range(4)) / 4


def refill_recoveries(out):
    """Return the unsigned hardware counter, or None when it is unavailable."""
    value = getattr(out, "dma_refill_recoveries", None)
    return value if type(value) is int and 0 <= value <= 0xFFFFFFFF else None


def percentile(samples, percent):
    """Nearest rank for a sorted sample. A missing observation is reported as -1."""
    return samples[(len(samples) * percent + 99) // 100 - 1] if samples else -1


def startup(project_text):
    class BenchLink(Link):
        def poll(self):
            return ()

    class BenchEngine(engine.Engine):
        def _load_project(self):
            loaded, errors = project.load(project_text)
            if errors:
                raise ValueError("starter project refused: " + ", ".join(errors))
            return loaded, errors

        def _load_hooks(self):
            hooks.reset()

        def _in_time_order(self, events, now):
            # Poll the hardware as usual, but do not let inputs change or save the benchmark project.
            return ()

    # Capture the successful allocation. The preferred size can differ from the one that fits on the box.
    make_mixer = hw.Hardware._make_mixer
    buffer_bytes = 0

    def measured_mixer(voices, *size):
        nonlocal buffer_bytes
        mixer = make_mixer(voices, *size)
        # Older engines omit the size argument and have a single fixed setting.
        buffer_bytes = size[0] if size else getattr(hw, "MIX_BUFFER_BYTES", 1024)
        return mixer

    hw.Hardware._make_mixer = staticmethod(measured_mixer)
    try:
        box = BenchEngine(link=BenchLink())
    finally:
        hw.Hardware._make_mixer = staticmethod(make_mixer)

    if not (box.hw.out and box.hw.dirt and box.hw.echo and box.hw.send_synth):
        raise RuntimeError("the bench needs working audio output, drive, lo-fi, echo and effect send")
    if not box.display or not box.display.ok:
        raise RuntimeError("the bench needs a working screen")
    if box.boot.playing:
        box._boot_end()
    return box, buffer_bytes


def measure_audio(hardware):
    hardware.out.stop()
    gc.collect()
    quiet = average_work_ms()

    hardware.play_notes([synthio.Note(frequency=f) for f in (110, 220, 330)])
    hardware.play_send([synthio.Note(frequency=f) for f in (110, 220, 330)])
    hardware.out.play(getattr(hardware, "loud", None) or hardware.mixer)
    work_ms()  # let the new stream settle before timing it
    playing = average_work_ms()
    hardware.synth.release_all()
    hardware.send_synth.release_all()

    say("work_quiet_ms", round(quiet, 2))
    say("work_playing_ms", round(playing, 2))
    say("audio_cost_pct", round(100 * (playing - quiet) / quiet, 1))
    gc.collect()
    say("mem_free", gc.mem_free())
    start = time.monotonic_ns()
    gc.collect()
    say("gc_ms", round((time.monotonic_ns() - start) / 1000000, 1))


def measure_beat(box, duration_ms):
    clock = box.clock
    late, refreshes, collections = [], [], []

    collect = engine._gc_collect

    def timed_collect():
        start = time.monotonic_ns()
        collect()
        collections.append((time.monotonic_ns() - start) / 1000000)

    refresh = box.display.refresh

    def timed_refresh(now=None):
        start = clock()
        refresh(now)
        refreshes.append(clock() - start)

    play = box._play_beat_sounds

    def timed_steps(now):
        dispatch = clock()
        played = play(now)
        # The engine can pass an earlier event timestamp. Use the real dispatch clock for lateness.
        for index in range(played):
            late.append(dispatch - box.beat.due_times[index])
        return played

    start = clock()
    while clock() - start < 2500:
        box.tick(clock())

    engine._gc_collect = timed_collect
    box.display.refresh = timed_refresh
    box._play_beat_sounds = timed_steps
    passes = long_passes = worst = 0
    recoveries_before = refill_recoveries(box.hw.out)
    box._cmd_beat({"action": "play"})
    start = clock()
    try:
        now = start
        while now - start < duration_ms:
            box.tick(now)
            end = clock()
            elapsed = end - now
            passes += 1
            worst = max(worst, elapsed)
            if elapsed > 30:
                long_passes += 1
            now = clock()
        recoveries_after = refill_recoveries(box.hw.out)
    finally:
        engine._gc_collect = collect
        box.display.refresh = refresh
        box._play_beat_sounds = play
        box._cmd_beat({"action": "stop"})

    if not late or not refreshes or not box.display.ok:
        raise RuntimeError("the bench did not observe a playing beat and a working screen")

    late.sort()
    refreshes.sort()
    say("steps", len(late))
    say("late_p50_ms", percentile(late, 50))
    say("late_p95_ms", percentile(late, 95))
    say("late_max_ms", late[-1])
    say("late_over_20ms", sum(1 for value in late if value > 20))
    say("passes", passes)
    say("passes_over_30ms", long_passes)
    say("worst_pass_ms", worst)
    say("screen_sends", len(refreshes))
    say("screen_p95_ms", percentile(refreshes, 95))
    say("screen_max_ms", refreshes[-1])
    say("engine_gcs", len(collections))
    say("engine_gc_max_ms", round(max(collections), 1) if collections else -1)
    counted = recoveries_before is not None and recoveries_after is not None
    recovered = (recoveries_after - recoveries_before) & 0xFFFFFFFF if counted else -1
    say("dma_refill_recoveries", recovered)


def run(project_text, duration_ms):
    if not hasattr(engine, "_gc_collect"):
        raise RuntimeError("update the 313 engine before running the audio bench")
    say("firmware", os.uname().version)
    say("cpu_mhz", microcontroller.cpu.frequency // 1000000)
    box, buffer_bytes = startup(project_text)
    measure_audio(box.hw)
    measure_beat(box, duration_ms)
    # The engine may have moved to a bigger mixer after a long garbage collection: report the one it ended on.
    say("mix_buffer_bytes", getattr(box.hw, "mixer_bytes", buffer_bytes))
    print("DONE 1")
