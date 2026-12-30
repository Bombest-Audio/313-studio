import { describe, expect, it } from 'vitest';
import { suggest } from '../src/errors/completions';
import { explain, KNOWN } from '../src/errors/friendly';

const tb = (last: string) => `Traceback (most recent call last):\n  File "my_box.py", line 7, in hit\n${last}`;

describe('friendly errors for the sound words', () => {
  it('knows note, play, stop and tweak on a sound, make on the sounds, and note on box', () => {
    expect(KNOWN.Sound).toEqual(expect.arrayContaining(['note', 'play', 'stop', 'tweak']));
    expect(KNOWN.Sounds).toEqual(expect.arrayContaining(['make']));
    expect(KNOWN.module).toContain('note');
  });

  it('says "did you mean" for a misspelt sound setting', () => {
    expect(explain(tb("AttributeError: 'Sound' object has no attribute 'twaek'")).message).toBe('Line 7: A sound has no setting called twaek. Did you mean tweak?');
    expect(explain(tb("AttributeError: 'Sound' object has no attribute 'nte'")).fix).toEqual({ from: 'nte', to: 'note' });
    expect(explain(tb("AttributeError: 'Sounds' object has no attribute 'mkae'")).message).toContain('Did you mean make?');
  });

  it('says "did you mean" for a misspelt word in make or tweak', () => {
    const like = explain(tb("TypeError: unexpected keyword argument 'lik'"));
    expect(like.message).toBe('Line 7: lik is not a word this call takes. Did you mean like?');
    expect(like.fix).toEqual({ from: 'lik', to: 'like' });
    expect(explain(tb("TypeError: tweak() got an unexpected keyword argument 'brigt'")).message).toContain('Did you mean bright?');
    expect(explain(tb("TypeError: unexpected keyword argument 'zzzzzzzz'")).message).toContain('Try one of: like, note');
  });

  it('turns the box\'s own move and preset errors into a one-click fix', () => {
    const move = explain(tb('ValueError: tweak: there is no move called brigt. Did you mean bright? Moves: bright, punch, length, space, fat'));
    expect(move.message).toBe('Line 7: There is no move called brigt. Did you mean bright?');
    expect(move.fix).toEqual({ from: 'brigt', to: 'bright' });
    const preset = explain(tb('ValueError: like "pluk" is not a preset. Did you mean "pluck"?'));
    expect(preset.fix).toEqual({ from: 'pluk', to: 'pluck' });
  });

  it('suggests the new names while typing', () => {
    expect(suggest('box.sounds["bass"].tw')?.names).toEqual(['tweak']);
    expect(suggest('box.sounds["slot1"].re')?.names).toEqual(['record', 'recorded']);
    expect(suggest('box.sounds.ma')?.names).toEqual(['make']);
    expect(suggest('box.no')?.names).toEqual(['note']);
  });
});
