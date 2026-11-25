import { lacksSensor, type Sensor } from '../project/sensors';

// Twelve music product ideas for the 2:00 sprint, shown on the Box page under "Idea sparks". Inspiration only:
// picking one changes nothing in the project. Every ask works with docs/box-api.md on all three boxes, so it names pads and
// knobs by number, never a sound only one box has. `first` says what to do before it works.
export type Part = 'pads' | 'beat' | 'knobs' | 'keys' | 'screen' | 'motion' | 'hand' | 'midi' | 'mic' | 'effects';

export const PART_WORDS: Record<Part, string> = {
  pads: 'pads', beat: 'beat', knobs: 'knobs', keys: 'keys', screen: 'screen', motion: 'tilt and shake',
  hand: 'hand sensor', midi: 'MIDI', mic: 'recorded sounds', effects: 'effects',
};

export interface Spark {
  name: string;
  who: string;
  parts: Part[];
  /** A first ask the team can paste into "What do you want?" on the Code page as it is, or change. */
  ask: string;
  /** What to change first on a new box, if anything. */
  first?: string;
}

export const SPARKS: Spark[] = [
  { name: 'Drum box for a crew', who: 'A crew that wants its own beat for a dance or a cypher.', parts: ['pads', 'beat', 'knobs'],
    ask: 'Every 0.1 seconds, set the pitch of the sound on pad 1 from knob 1, from 40 to 90 Hz.' },
  { name: 'Bass or melody synth', who: 'Someone who hums melodies and wants to play them.', parts: ['pads', 'knobs'],
    ask: 'Make the 16 pads play the sound on pad 1 as a C major scale, low to high. Let knob 2 set how long notes ring.' },
  { name: 'Rhythm game', who: 'Friends who like a challenge.', parts: ['pads', 'beat', 'screen'],
    ask: 'Hit the pad on the beat: add one point when I press pad 1 on step 0, 4, 8 or 12. Show the score on the screen.' },
  { name: 'Controller for a laptop music app', who: 'A producer who makes beats on a laptop.', parts: ['midi', 'pads', 'knobs'],
    ask: 'Send a MIDI note for each pad. Send knob 1 as controller 74.',
    first: 'Turn on MIDI in Controls, then MIDI first.' },
  { name: 'Looper or sampler', who: 'A beatmaker who wants sounds from real life.', parts: ['mic', 'pads'],
    ask: 'Put a different recording on each of pads 1 to 4. Show the name of the sound on the screen when I play it.',
    first: 'Record four sounds on the Sounds page first.' },
  { name: 'DJ effects box', who: 'A DJ who changes the sound live while the beat plays.', parts: ['pads', 'effects', 'screen'],
    ask: 'While I hold pad 9, crunch everything with box.effects and show CRUNCH. When I let go, make it dry again and show DRY.' },
  { name: 'Air instrument', who: 'A performer who wants to play without touching anything.', parts: ['hand', 'screen'],
    ask: 'While my hand is near the window, play the sound on pad 1. Let my hand distance set its pitch, from 60 to 300 Hz.',
    first: 'This one needs a box with the hand sensor.' },
  { name: 'Practice tool', who: 'A drummer or singer who practices alone.', parts: ['beat', 'screen', 'pads'],
    ask: 'Show the beat number, 1 to 4, on the screen. Play the sound on pad 9 on every beat.' },
  { name: 'Music toy for little kids', who: 'Little kids who love loud, simple sounds.', parts: ['pads', 'screen'],
    ask: 'When a pad is pressed, show a big word for it on the screen, like BOOM or DING.' },
  { name: 'Hype box', who: 'A team or a crowd at a game or an event.', parts: ['pads', 'screen'],
    ask: 'When I hit pad 8, show GO TEAM and play the sound on pad 12 three times, half a second apart.' },
  { name: 'Neighborhood soundscape', who: 'Your block, told in its own sounds.', parts: ['mic', 'pads', 'beat'],
    ask: 'Put my recordings on pads 1 to 4. Play the first one on step 0 of every bar.',
    first: 'Record sounds around you on the Sounds page first.' },
  { name: 'Beat battle', who: 'Two friends who take turns.', parts: ['pads', 'beat', 'screen'],
    ask: 'Count hits for player 1 on pads 1 to 8 and player 2 on pads 9 to 16. Show both scores on the screen.',
    first: 'A new box has one pattern. Make a second pattern first, one for each player: tap PATTERN, hit pad 2, tap PATTERN.' },
];

/** The sparks this box can do: one that needs a sensor the box said it lacks is left out. */
export function sparksFor(sensors: readonly Sensor[] | null): Spark[] {
  return SPARKS.filter(({ parts }) => !parts.some((p) => (p === 'motion' || p === 'hand') && lacksSensor(sensors, p)));
}
