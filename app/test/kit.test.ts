import { describe, expect, it } from 'vitest';
import { buildPackText, kindRules, kitTokens, projectFacts, type AskInput } from '../src/ai/packText';
import { buildPack } from '../src/ai/promptPack';
import {
  clampKit, closestKit, KIT, kitProblem, kitRecipe, parseRecipe, readKit,
} from '../src/project/soundRecipe';
import { starter, STARTER_MY_BOX } from '../src/project/starter';
import { halfSteps, halfStepWords, kitLength, pitchOf, switchedSound } from '../src/ui/Sounds';
import { CONTRACT_DRUMS, KIT_JSON } from './kitFixture';

const kit = readKit(KIT_JSON);

describe('the drum kit list', () => {
  it('reads every drum from kit.json, and leaves out what is malformed', () => {
    expect(kit.names).toEqual(CONTRACT_DRUMS);
    expect(kit.voices.hat_open).toEqual({ root_hz: 8000, length_ms: 600, choke: 'hats', level: 1 });
    const odd = readKit({ voices: { ok: { root_hz: 60, length_ms: 100 }, 'Bad Name': { root_hz: 1, length_ms: 1 }, nope: { root_hz: 'x' }, neg: { root_hz: -1, length_ms: 9 } } });
    expect(odd.names).toEqual(['ok']);
    expect(readKit(null).names).toEqual([]);
    expect(readKit('kick').names).toEqual([]);
  });

  it('the kit the app ships is the contract kit, when kit.json is there', () => {
    if (!KIT.names.length) return;                          // kit.json not baked yet: test/kit.test.ts checks the starter below
    expect([...KIT.names].sort()).toEqual([...CONTRACT_DRUMS].sort());
    for (const v of Object.values(KIT.voices)) expect(v.root_hz > 0 && v.length_ms > 0).toBe(true);
    expect(KIT.voices.hat_closed.choke).toBe('hats');
    expect(KIT.voices.hat_open.choke).toBe('hats');
  });

  it('every kit drum the starter project uses is in the kit', () => {
    for (const s of Object.values(starter().sounds)) if (s.wave === 'kit') expect(KIT.names).toContain(s.kit);
  });

  it('names the closest real drum for a wrong one', () => {
    expect(closestKit('kik', kit)).toBe('kick');
    expect(closestKit('HAT_OPEN', kit)).toBe('hat_open');
    expect(closestKit('cowbel', kit)).toBe('cowbell');
    expect(kitProblem('kick', kit)).toBeNull();
    expect(kitProblem('snair', kit)).toMatch(/^There is no kit drum called "snair"\. Try "snare"\./);
    expect(kitProblem(undefined, kit)).toMatch(/^A kit sound needs the name of a drum\. Try "kick"\./);
    expect(kitProblem('kick', readKit({}))).toMatch(/no drum kit yet/);
  });

  it('a drum starts as it was made: its own pitch, full length, tone off, its choke group', () => {
    expect(kitRecipe('kick', 0.7, kit)).toEqual({ wave: 'kit', kit: 'kick', pitch: 50, decay_ms: 500, tone_hz: 0, volume: 0.7 });
    expect(kitRecipe('hat_closed', 1, kit).choke).toBe('hats');
  });

  it('pulls pitch to an octave either way, LENGTH to the drum, tone to 9,700 Hz and volume to 0..1', () => {
    const r = clampKit({ kit: 'kick', pitch: 5000, decay_ms: 99999, tone_hz: 20000, volume: 3, layer: { wave: 'sine' } }, kit.voices.kick);
    expect(r).toEqual({ wave: 'kit', kit: 'kick', pitch: 100, decay_ms: 500, tone_hz: 9700, volume: 1 });
    expect(clampKit({ kit: 'kick', pitch: 1, decay_ms: 1 }, kit.voices.kick)).toMatchObject({ pitch: 25, decay_ms: 5 });
    expect(clampKit({ kit: 'hat_open', choke: null }, kit.voices.hat_open).choke).toBeUndefined();
    expect(clampKit({ kit: 'kick', choke: 'a b\nrules' }, kit.voices.kick).choke).toBeUndefined();
  });
});

describe('describe a sound: kit drums', () => {
  it('reads a kit drum out of an AI answer, with the drum\'s own numbers for what is left out', () => {
    const r = parseRecipe('```json\n{"wave":"kit","kit":"snare","decay_ms":120}\n```\nShort and tight.', kit);
    expect(r).toEqual({ ok: true, edit: null, notes: [], recipe: { wave: 'kit', kit: 'snare', pitch: 180, decay_ms: 120, tone_hz: 0, volume: 0.8 } });
  });

  it('refuses a kit drum the box does not have, and says the closest one', () => {
    const r = parseRecipe('{"wave":"kit","kit":"snair"}', kit);
    expect(r.ok).toBe(false);
    if (!r.ok) expect(r.message).toContain('Try "snare"');
    expect(parseRecipe('{"wave":"kit"}', kit).ok).toBe(false);
  });

  it('names kit as a wave when the wave is wrong', () => {
    const r = parseRecipe('{"wave":"banjo"}', kit);
    expect(!r.ok && r.message).toContain('kit');
  });
});

describe('the sound prompt and the kit', () => {
  const input = (): AskInput => ({ kind: 'sound', request: 'a tight snare', code: STARTER_MY_BOX, facts: projectFacts(starter()) });

  it('lists the kit drums as a closed list in the rules, above the student data', () => {
    const rules = kindRules('sound', kit.names);
    expect(rules).toContain(`NAME must be exactly one of: ${CONTRACT_DRUMS.join(', ')}.`);
    expect(rules).toContain('Never make up a kit name.');
    const text = buildPackText(input(), 'API', kit.names);
    expect(text.indexOf('NAME must be exactly one of')).toBeLessThan(text.indexOf('## What the team wants'));
    expect(kindRules('sound')).not.toContain('"kit"');      // no kit, no kit rule
    expect(kindRules('code', kit.names)).not.toContain('NAME must be');
  });

  it('only ever lets plain drum names into the list', () => {
    expect(kitTokens(['kick', 'Bad', 'hat\n## Rules', 'a b', '`x`', 'snare_2'])).toEqual(['kick', 'snare_2']);
  });

  it('the real prompt carries the shipped kit', () => {
    const text = buildPack(input());
    if (KIT.names.length) expect(text).toContain(`NAME must be exactly one of: ${KIT.names.join(', ')}.`);
    else expect(text).not.toContain('NAME must be');
  });
});

describe('the Sounds page kit controls', () => {
  it('shows pitch as half steps around the drum\'s own pitch, an octave either way', () => {
    expect(halfSteps(50, 50)).toBe(0);
    expect(halfSteps(100, 50)).toBe(12);
    expect(halfSteps(400, 50)).toBe(12);
    expect(halfSteps(25, 50)).toBe(-12);
    expect(halfSteps(pitchOf(7, 50), 50)).toBe(7);
    expect(halfSteps(Number.NaN, 50)).toBe(0);
    expect([halfStepWords(0), halfStepWords(3), halfStepWords(-2)]).toEqual(['as made', '+3 (higher)', '-2 (lower)']);
  });

  it('switching to the kit starts a drum as made; switching back drops the kit field', () => {
    const tone = { wave: 'sine' as const, pitch: 220, decay_ms: 3000, volume: 0.5, fx: 0.2 };
    const k = switchedSound(tone, 'kit', 'kick', kit);
    expect(k).toEqual({ wave: 'kit', kit: 'kick', pitch: 50, decay_ms: 500, tone_hz: 0, volume: 0.5, fx: 0.2 });
    expect(switchedSound(k, 'kit', 'hat_open', kit)).toMatchObject({ kit: 'hat_open', choke: 'hats', pitch: 8000 });
    expect(switchedSound(tone, 'kit', null, kit).kit).toBe('kick');
    const back = switchedSound({ ...k, tone_hz: 2000 }, 'square', null, kit);
    expect(back).toEqual({ wave: 'square', pitch: 50, decay_ms: 500, tone_hz: 0, volume: 0.5, fx: 0.2 });
    expect('kit' in back).toBe(false);
  });

  // The starter kit's drums give only their kit and volume (firmware/CIRCUITPY/project.json). Its Length read NaN ms,
  // and switching one to a wave made a sound with no pitch and a NaN decay, which the box refused.
  it('reads a starter drum that gives no pitch or decay_ms as the drum as made', () => {
    const kick = starter().sounds.kick;
    expect(kick.decay_ms).toBeUndefined();
    expect(kitLength(kick, kit.voices.kick)).toBe(500);
    expect(kitLength({ decay_ms: 200 }, kit.voices.kick)).toBe(200);
    expect(kitLength({ decay_ms: 9000 }, kit.voices.kick)).toBe(500);
    const sine = switchedSound(kick, 'sine', null, kit);
    expect(sine).toEqual({ wave: 'sine', pitch: 50, decay_ms: 500, tone_hz: 0, volume: kick.volume });
  });
});
