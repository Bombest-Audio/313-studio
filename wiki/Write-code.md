# Write code

The box already plays the pads, the beat and the knobs. Your file, `my_box.py`, adds to that. Open **Code** in the app,
change something, and press **Run on box**.

## Your first change

```python
import box

@box.on_pad
def pad_hit(n):
    if n == 15:
        box.screen.text("DROP!")
        box.beat.next_pattern()
```

Change `DROP!` to another word, press **Run on box**, and hit pad 16.

In code, pads count from 0. Pad 1 is `n == 0` and pad 16 is `n == 15`.

## When your code runs

The line with the `@` is a hook. It tells the box when to run the function under it.

| Hook | Runs when |
| --- | --- |
| `@box.on_pad` | a pad plays |
| `@box.on_release` | that pad is let go |
| `@box.on_key` | a key is pressed |
| `@box.on_step` | the beat plays a step |
| `@box.every(0.05)` | again and again, here 20 times a second |
| `@box.on_start` | once, when the box starts |

## Three things to try

Turn knob 1 into a pitch bend for the kick:

```python
@box.every(0.05)
def bend():
    box.sounds["kick"].pitch = 49 + box.knobs.one * 40
```

Speed up a little every time you hit pad 13:

```python
@box.on_pad
def faster(n):
    if n == 12:
        box.beat.tempo += 5
        box.screen.number(box.beat.tempo, "BPM")
```

Play a chord:

```python
box.sounds.make("keys", like="ep_keys")

@box.on_pad
def chord(n):
    if n == 13:
        for note in ("A3", "C4", "E4"):
            box.sounds["keys"].play(note)
```

## Rules

- No `while True` and no `time.sleep()`. They freeze the box. Use `@box.every`.
- Import only `box`, `math` and `random`.
- If your code crashes, the beat keeps playing and the app names the line. Fix it and press **Run on box**.
- Press **Back to last working** to get the last version that ran.

Everything you can use is in [the box API](https://github.com/Bombest-Audio/313-studio/blob/main/docs/box-api.md). Press **Copy the box API for any AI chat** to give it to an
AI chat before you ask for help.
