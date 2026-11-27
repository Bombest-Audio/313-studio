# Melody game: an example team product

**Why.** Teams should see that a game is something they can make with the box. It is an example, so it holds only the
basics. What to add is left to the teams, and the code and its card list no ideas.

**What it does.** One bar the box plays a melody and the 4x4 screen grid lights the pads (LISTEN). The next bar the
player plays it back on the same pads (YOUR TURN). Then the screen shows the count, like 4 OF 5, and it goes round again.

**How.** `firmware/examples/rhythm_game.py` and its project file replace the old rhythm game starter, which named a
random pad and gave a whole bar to hit it. The id stays `rhythm_game`, so saved projects still load. The card reads Melody game.

- Pattern 1 is the melody and pattern 2 is the player's bar, so a team writes its tune on the Beat page.
- Steps 1 to 4 of each bar are the count-in. Text covers the grid, so it shows only then.
- A note counts on its step, or on the step before it. Late does not count. Extra pads cost nothing.
- The kick is on no pad, so it lights nothing.
- Notes, not just pads, are compared: the same sound on another pad counts too.

**Limits.** Team code sees steps, not milliseconds, so timing is judged by the 16th note. No engine change.

**Not in it.** Lives, levels, combos, high scores, random melodies, penalties.

**Approaches.** A fourth box beside D, S and E: it needs a table sign, decks, host files and the same-clicks contract, ten
days before the event. A second game next to the old starter: two cards for one idea. Replacing the old starter: picked.

**Rule change.** "No video games" is gone from the non-goals in `2026-11-22-day-plan-enhancements-design.md`.

**Not checked.** A real box: how the timing feels with its sound delay.
