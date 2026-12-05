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

import { saveFailureWords } from '../src/app';

describe('saveFailureWords', () => {
  it('explains a read-only box as recovery mode, in plain words', () => {
    const words = saveFailureWords('Traceback (most recent call last):\n  File "<stdin>", line 2, in <module>\nOSError: [Errno 30] Read-only filesystem');
    expect(words).toMatch(/recovery mode/);
    expect(words).toMatch(/without holding MUTE/);
    for (const sentence of words.split(/(?<=[.:])\s+/)) expect(sentence.split(/\s+/).length).toBeLessThan(25);
    expect(words).not.toMatch(/[–—]/);
  });
  it('leaves other failures as they are', () => {
    expect(saveFailureWords('The box disconnected. Connect it and try again.')).toBe('The box disconnected. Connect it and try again.');
  });
});

import { boxHasSound } from '../src/app';

describe('boxHasSound', () => {
  it('sends a screen pad to the box when the box has the sound, or has not said', () => {
    expect(boxHasSound(['kick', 'snare'], 'kick')).toBe(true);
    expect(boxHasSound(null, 'kick')).toBe(true);
    expect(boxHasSound(['kick'], 'my_recording')).toBe(false);     // made here, not saved yet: plays here only
  });
});
