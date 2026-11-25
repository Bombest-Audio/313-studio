import { readFileSync } from 'node:fs';
import { describe, expect, it } from 'vitest';
import { starter } from '../src/project/starter';
import { Knobs } from '../src/ui/Knobs';
import { Midi } from '../src/ui/Midi';
import { textIn } from './helpers';
import { KEYS, MORE, NO_SHOULDERS, PADS_COPY, SHIFT_COMBOS } from '../src/ui/Keys';

const isPlain = (node: unknown) => typeof (node as { type?: unknown }).type === 'string';

// The Keys page copies docs/box-ux.md section D word for word. This keeps the two the same.
const spec = new TextDecoder().decode(readFileSync(new URL('../../docs/box-ux.md', import.meta.url)));
const sectionD = spec.slice(spec.indexOf('## D. Keys panel copy'), spec.indexOf('## E.'));
const rows = new Map(
  [...sectionD.matchAll(/^\| (.+?) \| (.+?) \|$/gm)].filter((m) => m[1] !== 'Key' && m[1] !== '---').map((m) => [m[1], m[2]]),
);

describe('the Keys page', () => {
  it('says every row of the spec, with the same words', () => {
    const page = [...PADS_COPY, ...KEYS, ...SHIFT_COMBOS, ...NO_SHOULDERS, ...MORE];
    expect(page.map(([name]) => name).sort()).toEqual([...rows.keys()].sort());
    for (const [name, text] of page) expect(text, name).toBe(rows.get(name));
  });

  it('names the knobs by number, as the lessons and the Knobs page do', () => {
    const text = JSON.stringify([...PADS_COPY, ...KEYS, ...SHIFT_COMBOS, ...MORE]);
    expect(text).not.toMatch(/\b(TONE|DECAY|FX)\b/);
    const props = { project: starter(), onChange: () => {} };
    const words = (page: typeof Midi | typeof Knobs) => textIn((page(props).props.children as unknown[]).slice(0, -1).filter(isPlain));   // the last part is Show the code
    expect(words(Midi)).toMatch(/Knob 1.*Knob 2.*Knob 3/);
    expect(words(Midi)).not.toMatch(/TONE|DECAY|FX/);
    expect(words(Knobs)).toContain('On the board they are marked TONE, DECAY and FX.');
  });

  it('names every key and the two stand-in chords', () => {
    for (const key of ['PLAY', 'LIVE', 'STEP', 'PATTERN', 'MUTE', 'SOUND', 'TEMPO', 'SHIFT']) {
      expect(KEYS.map(([name]) => name)).toContain(key);
      if (key !== 'SHIFT') expect(SHIFT_COMBOS.map(([name]) => name)).toContain(`SHIFT + ${key}`);
    }
    expect(NO_SHOULDERS[0][1]).toContain('SOUND and PATTERN together');
    expect(NO_SHOULDERS[0][1]).toContain('STEP and MUTE together');
  });
});
