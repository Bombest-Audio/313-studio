"""Add-on timing payload. bench_addons.py sends bench_audio_box.py, then this file, then a run_addons(...) call.
It reuses bench_audio_box's startup() and measure_beat(), and prints every metric with a prefix so the two beat runs
(add-ons idle, add-ons read) can sit side by side. docs/addon-timing.md says what the numbers mean."""
import time

_PREFIX = ""


def say(name, value):            # replaces bench_audio_box.say: measure_beat() looks it up when it runs
    print("BENCH", _PREFIX + name, value)


def time_ticks(box, seconds_each):
    """Each add-on's own step (Addon.tick), timed in microseconds with the beat stopped and the bus to itself.
    Leaves every add-on wanted and set up, as a team that reads all of them would."""
    hardware = box.hw
    for name, addon in sorted(hardware.addons.items()):
        addon.wanted = True
        worst = total = count = 0
        end = time.monotonic_ns() + int(seconds_each * 1000000000)
        while not hardware.i2c.try_lock():
            pass
        try:
            while time.monotonic_ns() < end:
                now = box.clock()
                if not addon.ready(now):
                    continue
                start = time.monotonic_ns()
                addon.tick(now, hardware._bus)
                took = (time.monotonic_ns() - start) // 1000
                worst = max(worst, took)
                total += took
                count += 1
        finally:
            hardware.i2c.unlock()
        say("ticks_" + name, count)
        say("tick_us_max_" + name, worst)
        say("tick_us_mean_" + name, total // count if count else -1)


def run_addons(project_text, duration_ms, seconds_each):
    global _PREFIX
    say("firmware", os.uname().version)                 # noqa: F821 (os: bench_audio_box.py imports it)
    box, _ = startup(project_text)                    # noqa: F821 (bench_audio_box.py, sent first)
    hardware = box.hw
    names = sorted(hardware.addons)
    if not names:
        raise RuntimeError("no add-on answered at startup: plug them in and run again")
    say("addons", "+".join(names))
    _PREFIX = "idle_"
    measure_beat(box, duration_ms)                    # noqa: F821
    _PREFIX = ""
    time_ticks(box, seconds_each)
    plan = hardware.addon_budget
    plan.reset_stats()
    _PREFIX = "read_"
    measure_beat(box, duration_ms)                    # noqa: F821
    _PREFIX = ""
    say("addon_steps", plan.steps)
    say("addon_step_max_ms", plan.longest_step)
    say("addon_pass_max_ms", plan.longest_pass)
    say("addon_waits", plan.waits)
    for name in names:
        say("expected_ms_" + name, plan.cost.get(name, -1))
    print("DONE 1")
