import { describe, expect, it } from 'vitest';
import { fixSection, SECTIONS } from '../src/ui/Controls';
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
