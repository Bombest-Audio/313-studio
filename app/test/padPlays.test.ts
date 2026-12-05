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
