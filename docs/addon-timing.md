# Add-on timing: keeping the beat on time with sensors plugged in

Plug-in add-ons (`box.addons[...]`, `firmware/CIRCUITPY/lib/box/addonread.py`) share the I2C bus with the screen.
Every read is a blocking I2C transfer: CircuitPython waits as long as the chip takes, including while a chip holds
the clock low. A Codex review of PR #52 found that `Hardware.poll` did every wanted add-on's transfers (up to three
each) at the start of each sensor tick, before `Engine.tick` looked for due beat steps. Several add-ons or one slow
one could make steps late, or make the loop drop them.

## How it works now

- `hw.poll` no longer touches the add-ons.
- `Engine.tick` plays the steps that are due first, then calls `hw.tick_addons(clock, beat.next_at)`.
- `addonbudget.py` (pure, tested on CPython) decides which add-ons get their next step on this pass:
  - An add-on steps only if the time it is expected to take, plus a 3 ms guard, ends before the next beat step.
    The expected time is learned from the last steps: a longer one replaces it, a shorter one brings it down
    halfway.
  - After the first add-on step, the scheduler defers further reads if it estimates they would take the pass
    beyond 4 ms. A blocking transfer can delay pad input if it runs longer than expected.
  - A pass starts with the first add-on the last pass left waiting, so a slow add-on is not passed over forever.
  - An add-on that finds no room for 2 s halves its expected time and tries again, so one slow read does not
    park it for the rest of the song.
  - A step that takes 10 ms or more is logged once per add-on.
- Tests: `firmware/tests/test_addonbudget.py`. On the pretend box, a touch add-on whose every transfer takes 13 ms
  leaves every step within one pretend tick (10 ms) of its time. With the beat deadline ignored, the same add-on
  makes steps up to 22 ms late.

What the plan cannot do: once a transfer has started, nothing can stop it. A chip that holds the bus longer than
it ever has before makes that one step late. The plan then expects that time, and the add-on waits for a gap big
enough for it.

## Measuring worst-case polling time on a real box

The pretend box shows that the plan works. It does not show what the real parts cost. This measurement does.

You need a box on the event firmware from this branch, the add-ons to test on the STEMMA QT port (a chain of all
of them is the worst case), and a Mac with pyserial.

1. Plug the add-ons in before the box starts. The box only looks for them at startup.
2. Close 313 Studio and anything else that holds the box's serial port.
3. From the repo root, run:

   ```sh
   python3 firmware/tools/bench_addons.py
   ```

   It restarts the box and takes about two minutes. Unsaved changes on the box are lost.

The bench plays the starter beat for 15 s with the add-ons idle (`idle_*`), then times each add-on's own I2C
step for 3 s with the beat stopped (`tick_us_*`), then plays the beat for another 15 s while every add-on is read as
often as it allows (`read_*`, `addon_*`).

| Metric | What it is |
|---|---|
| `tick_us_max_<name>`, `tick_us_mean_<name>` | One add-on step (up to three transfers), in microseconds. The worst-case polling time per add-on. |
| `addon_step_max_ms`, `addon_pass_max_ms` | The longest add-on step, and the most add-on time in one loop pass, with the beat playing (whole ms). |
| `addon_waits` | How often an add-on waited for room before the next step. |
| `expected_ms_<name>` | What the plan expected each add-on to take at the end. |
| `idle_late_max_ms`, `read_late_max_ms` (and `_p50`, `_p95`) | How late beat steps played, add-ons idle vs read. |
| `idle_worst_pass_ms`, `read_worst_pass_ms` | The longest loop pass. |

Pass: `read_late_max_ms` is no more than `idle_late_max_ms` + 2, `read_late_over_20ms` is 0, and
`addon_pass_max_ms` is no more than 4 + the largest `tick_us_max_*` (rounded up to whole ms). A failure means the
plan's numbers are wrong for these parts: record the table here and look at `GUARD_MS` and `PASS_MS` in
`addonbudget.py`.

## Results

Not measured yet. No add-on has been plugged into a box. Record each run here: date, box, firmware, add-ons
plugged in, and the bench's table.
