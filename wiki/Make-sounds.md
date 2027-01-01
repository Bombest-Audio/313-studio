# Make sounds

Open **Sounds** in the app, pick a sound, and hit its pad while you move the settings.

## The settings that matter most

| Setting | What you hear | Try |
| --- | --- | --- |
| Wave | The raw character | `sine` is round, `square` is hollow, `saw` is buzzy, `noise` is hiss |
| Pitch or note | How high or low it is | A kick sits near 50 Hz. `A4` is 440 Hz |
| Drop | The pitch falls at the start | This is what makes a kick or a tom punch |
| Length | How long it rings | Short for hats, long for a boom |
| Tone | How bright it is | Lower it to take the edge off |
| Echo | How much goes into the echo | A little on a snare, none on a kick |

Start from a preset when you want a bass, a lead or a pad. There are more than 40, from `sub_bass` to `steel_drum`. They are
listed in [the box API](https://github.com/Bombest-Audio/313-studio/blob/main/docs/box-api.md#notes-and-presets).

## Ask in words

The Sounds page can build a prompt for your AI chat from plain words like "warmer" or "more punch". Paste the answer back and
add the sound. [Sound words](https://github.com/Bombest-Audio/313-studio/blob/main/docs/sound-words.md) shows what each word changes.

## Recordings

You can record a sound with the computer's microphone, trim it, and put it on a pad. Recordings always play dry: the
echo, drive and lo-fi effects don't touch them.

Every field a sound can have is in [the project format](https://github.com/Bombest-Audio/313-studio/blob/main/docs/project-format.md#sound-recipe).
