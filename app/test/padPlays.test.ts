// A real box's pad press also plays on the computer, but only where the box itself would play it.
import { describe, expect, it } from 'vitest';
import { padPlays } from '../src/app';

describe('padPlays', () => {
  it('plays on the home screen and in SOUND, LIVE and REC', () => {
    for (const label of ['', 'SOUND', 'LIVE', 'REC']) expect(padPlays(label), label).toBe(true);
  });
  it('stays quiet while a mode key uses the pads', () => {
    for (const label of ['STEP', 'PAT 1', 'PAT 12', '120BPM', '90BPM', 'MUTE', 'MIC']) expect(padPlays(label), label).toBe(false);
  });
});

import { soundsOnStep } from '../src/app';

describe('soundsOnStep', () => {
  const beat = { patterns: [{ kick: 'x...x...x..x....', snare: '....x.......x...', hat: 'x.x.x.x.x.x.x.x.' }, { bass: '..x.............' }] };
  it('lists the sounds hit on that step of that pattern', () => {
    expect(soundsOnStep(beat, 0, 0)).toEqual(['kick', 'hat']);
    expect(soundsOnStep(beat, 0, 4)).toEqual(['kick', 'snare', 'hat']);
    expect(soundsOnStep(beat, 0, 1)).toEqual([]);
    expect(soundsOnStep(beat, 1, 2)).toEqual(['bass']);
  });
  it('is empty for a pattern or step that is not there', () => {
    expect(soundsOnStep(beat, 5, 0)).toEqual([]);
    expect(soundsOnStep(beat, 0, 16)).toEqual([]);
    expect(soundsOnStep(undefined, 0, 0)).toEqual([]);
  });
});
