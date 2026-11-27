import { describe, expect, it } from 'vitest';
import { PADS } from '../src/ui/boxLayout';
import { hold } from '../src/ui/BoxModel';
import { knobLabel, knobWords, shortTarget } from '../src/ui/knobLabel';
import { isTyping, PAD_LETTERS, padForCode, PadKeys } from '../src/ui/padKeys';
import { TARGETS } from '../src/project/options';
import { startingProject } from '../src/project/starter';

const key = (code: string, over = {}) => ({ code, repeat: false, ctrlKey: false, altKey: false, metaKey: false, target: null, ...over });
const field = { closest: () => ({}) } as unknown as EventTarget;

function keys() {
  const said: string[] = [];
  return { said, pads: new PadKeys((n, on) => said.push(`${n + 1}${on ? ' on' : ' off'}`)) };
}

describe('letter keys for the pads', () => {
  it('lays the keys out like the pads: Z is pad 1 and 4 is pad 16', () => {
    expect(PAD_LETTERS.join('')).toBe('ZXCVASDFQWER1234');
    expect(PAD_LETTERS).toHaveLength(PADS.length);
    expect(['KeyZ', 'KeyV', 'KeyA', 'KeyR', 'Digit1', 'Digit4'].map(padForCode)).toEqual([0, 3, 4, 11, 12, 15]);
    for (const code of ['KeyB', 'Digit5', 'Numpad1', 'Space', 'Enter', '']) expect(padForCode(code)).toBeNull();
  });
  it('plays chords and lets go of each key on its own', () => {
    const { said, pads } = keys();
    for (const code of ['KeyZ', 'KeyC', 'KeyS']) pads.keyDown(key(code));
    pads.keyUp({ code: 'KeyC' });
    pads.keyUp({ code: 'KeyC' });
    expect(said).toEqual(['1 on', '3 on', '6 on', '3 off']);
  });
  it('ignores key repeat and other keys', () => {
    const { said, pads } = keys();
    pads.keyDown(key('KeyZ'));
    pads.keyDown(key('KeyZ', { repeat: true }));
    pads.keyDown(key('KeyZ'));                                  // a repeat the browser did not mark
    pads.keyDown(key('KeyP'));
    expect(said).toEqual(['1 on']);
  });
  it('stays out of typing and shortcuts', () => {
    const { said, pads } = keys();
    for (const over of [{ ctrlKey: true }, { altKey: true }, { metaKey: true }, { target: field }]) pads.keyDown(key('KeyZ', over));
    expect(said).toEqual([]);
    expect(isTyping({ closest: () => null })).toBe(false);
    expect(isTyping({ closest: () => null, isContentEditable: true })).toBe(true);
    expect(isTyping(null)).toBe(false);
  });
  it('always lets go, even with Ctrl down or in a field by then, and when the window loses the keyboard', () => {
    const { said, pads } = keys();
    pads.keyDown(key('KeyZ'));
    pads.keyDown(key('KeyX'));
    pads.keyUp(key('KeyZ', { ctrlKey: true, target: field }));
    pads.releaseAll();
    pads.releaseAll();
    pads.keyUp({ code: 'KeyX' });
    expect(said).toEqual(['1 on', '2 on', '1 off', '2 off']);
  });
});

describe('a part held in two ways', () => {
  it('goes down once and comes up when the last one lets go', () => {
    const held = new Set<string>();
    const said: boolean[] = [];
    const say = (on: boolean) => said.push(on);
    hold(held, 'pad 5', 'pointer', true, say);
    hold(held, 'pad 5', 'letter', true, say);
    hold(held, 'pad 5', 'letter', false, say);
    hold(held, 'pad 5', 'key', false, say);                     // it lost the keyboard: the mouse still holds it
    expect(said).toEqual([true]);
    hold(held, 'pad 5', 'pointer', false, say);
    hold(held, 'pad 5', 'pointer', false, say);
    expect(said).toEqual([true, false]);
    expect(held.size).toBe(0);
  });
});

describe('the knobs in the picture', () => {
  const map = (target: string) => ({ target, min: 0, max: 1 });
  it('says the number and the job now', () => {
    expect(knobLabel(0, map('fx.drive'))).toBe('1 Drive');
    expect(knobLabel(1, map('all.decay_ms'))).toBe('2 All length');
    expect(knobLabel(2, map('fx.echo.mix'))).toBe('3 Volume');
    expect(knobLabel(1, map('selected.decay_ms'))).toBe('2 Length');
    expect(knobLabel(0, map('none'))).toBe('1 No job');
    expect(knobLabel(0, undefined)).toBe('1 No job');
    expect(knobLabel(0, map('sounds.kick.pitch'))).toBe('1 kick pitch');
    expect(knobLabel(0, map('sounds.my_long_recording.pitch'))).toBe('1 Pitch');
    expect(knobLabel(0, map('constructor'))).toBe('1 constructor');
  });
  it('has a short name for every choice the app offers, and for every knob of every starting point', () => {
    const offered = TARGETS.map((t) => t.value);
    const mapped = ['beat_machine', 'pocket_synth', 'midi_controller', 'rhythm_game', 'addon_mod', 'toolkit', 'melodic_synth', 'effects_box']
      .flatMap((id) => Object.values(startingProject(id)?.knobs ?? {}).map((m) => m.target));
    for (const target of [...offered, ...mapped, 'all.tone_hz', 'all.decay_ms', 'all.attack_ms']) {
      expect(shortTarget(target).length).toBeLessThanOrEqual(12);
      expect(shortTarget(target)).not.toMatch(/[._]/);
    }
  });
  it('says the job in full for a screen reader', () => {
    expect(knobWords(0, map('fx.drive'))).toBe('Knob 1, Drive (crunch)');
    expect(knobWords(1, undefined)).toBe('Knob 2, Nothing');
  });
});
