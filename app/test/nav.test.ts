import { describe, expect, it } from 'vitest';
import { fixSection, SECTIONS, sectionsFor } from '../src/ui/Controls';
import { PANELS } from '../src/ui/PanelView';

describe('the left menu', () => {
  it('has six pages, in this order', () => {
    expect(PANELS.map(([id]) => id)).toEqual(['play', 'sounds', 'beat', 'controls', 'code', 'box']);
    expect(PANELS.map(([, label]) => label)).toEqual(['Play', 'Sounds', 'Beat', 'Controls', 'Code', 'Box']);
  });

  it('puts the nine parts of the box on the Controls page', () => {
    expect(SECTIONS.map(([id]) => id)).toEqual(['pads', 'knobs', 'keys', 'moves', 'hand', 'effects', 'screen', 'midi', 'addons']);
  });

  it('starts Controls on Pads when nothing good was stored', () => {
    expect(fixSection(undefined)).toBe('pads');
    expect(fixSection('chip')).toBe('pads');
    expect(fixSection('midi')).toBe('midi');
  });
});

describe('Controls sections on each box', () => {
  const ids = (...args: Parameters<typeof sectionsFor>) => sectionsFor(...args).map(([id]) => id);
  const all = SECTIONS.map(([id]) => id);

  it('a box that has not said keeps every section', () => expect(ids(null, [])).toEqual(all));

  it('a box with no sensors hides Moves, Hand and Add-ons, and shows Add-ons again when one is plugged in', () => {
    expect(ids([], [])).toEqual(['pads', 'knobs', 'keys', 'effects', 'screen', 'midi']);
    expect(ids([], ['touch'])).toContain('addons');
  });

  it('hides only the sensor a box lacks', () => {
    expect(ids(['motion'], [])).toEqual(all.filter((id) => id !== 'hand'));
    expect(ids(['hand'], [])).toEqual(all.filter((id) => id !== 'moves'));
  });
});
