import { describe, expect, it } from 'vitest';
import { encode, LinkParser } from '../src/serial/link';
import { base64Chunks, parseRawReply, writeFileScripts } from '../src/serial/rawRepl';
import { suggest } from '../src/errors/completions';
import { closest, errorLine, explain, KNOWN } from '../src/errors/friendly';
import { buildPack, extractBlock, lineDiff } from '../src/ai/promptPack';
import { projectFacts } from '../src/ai/packText';
import { NOISE_TOP, planVoices } from '../src/audio/virtualBox';
import type { SoundRecipe } from '../src/project/types';
import { setPath, starter, STARTER_MY_BOX } from '../src/project/starter';
import { countSteps, toggleStep } from '../src/ui/Beat';

describe('live link', () => {
  it('splits tagged messages from console text, across chunk boundaries', () => {
    const p = new LinkParser();
    const a = p.feed('313 engine 0.1\r\n@313 {"ev":"pad","n":2,"on":true}\r\n@313 {"st');
    expect(a.messages).toEqual([{ ev: 'pad', n: 2, on: true }]);
    expect(a.console).toBe('313 engine 0.1\n');
    const b = p.feed('ep":4,"pattern":0}\r\n>>> ');
    expect(b.messages).toEqual([{ step: 4, pattern: 0 }]);
    expect(b.console).toBe('>>> ');
  });

  it('counts bad JSON instead of throwing', () => {
    const p = new LinkParser();
    expect(p.feed('@313 {nope\n').messages).toEqual([]);
    expect(p.bad).toBe(1);
  });

  it('encodes commands as one tagged line', () => {
    expect(encode({ set: 'beat.tempo', v: 125 })).toBe('@313 {"set":"beat.tempo","v":125}\n');
  });
});

describe('raw REPL file writes', () => {
  it('chunks base64 on 3-byte boundaries so chunks decode independently', () => {
    const bytes = new Uint8Array(1000).map((_, i) => i % 256);
    const chunks = base64Chunks(bytes, 384);
    expect(chunks.length).toBe(3);
    const back = chunks.flatMap((c) => [...atob(c)].map((ch) => ch.charCodeAt(0)));
    expect(back).toEqual([...bytes]);
  });

  it('writes to a temp file, checks the size, then swaps', () => {
    const scripts = writeFileScripts({ path: '/my_box.py', data: 'import box\n' });
    expect(scripts[0]).toContain('open("/my_box.py.tmp", "wb")');
    const last = scripts[scripts.length - 1];
    expect(last).toContain('assert _n == 11');
    expect(last).toContain('os.rename("/my_box.py.tmp", "/my_box.py")');
  });

  it('parses raw replies', () => {
    expect(parseRawReply('OKsaved 11\r\n\x04\x04>')).toEqual({ ok: true, out: 'saved 11\r\n', err: '' });
    const bad = parseRawReply('OK\x04Traceback...\r\nOSError: [Errno 30] Read-only filesystem\r\n\x04>');
    expect(bad.ok).toBe(false);
    expect(bad.err).toContain('Read-only');
  });
});

describe('friendly errors', () => {
  const tb = [
    'Traceback (most recent call last):',
    '  File "lib/box/hooks.py", line 101, in safe_call',
    '  File "my_box.py", line 12, in faster',
    "AttributeError: 'Beat' object has no attribute 'tempoo'",
  ].join('\n');

  it('finds the my_box.py line, not the engine line', () => {
    expect(errorLine(tb)).toBe(12);
  });

  it('suggests the right name with a one-click fix', () => {
    const e = explain(tb);
    expect(e.message).toBe('Line 12: The beat has no setting called tempoo. Did you mean tempo?');
    expect(e.fix).toEqual({ from: 'tempoo', to: 'tempo' });
  });

  it('suggests an add-on read for a typo', () => {
    const e = explain('  File "my_box.py", line 4, in look\nAttributeError: \'Distance\' object has no attribute \'mn\'');
    expect(e.message).toBe('Line 4: The distance add-on has no setting called mn. Did you mean mm?');
  });

  it('names the add-ons in an unknown setting error', () => {
    expect(explain("AttributeError: 'Addons' object has no attribute 'touch'").message)
      .toBe('The add-ons have no setting called touch.');
  });

  it('handles NameError and SyntaxError', () => {
    expect(explain('  File "my_box.py", line 3\nNameError: name \'bx\' is not defined').message).toContain('Did you mean box?');
    expect(explain('  File "my_box.py", line 7\nSyntaxError: invalid syntax').message).toContain('missing colon');
  });

  it('knows the effects and the knobs by number', () => {
    expect(explain("AttributeError: 'Effects' object has no attribute 'ecko'").message).toBe('The effects have no setting called ecko. Did you mean echo?');
    expect(KNOWN.Knobs).toEqual(expect.arrayContaining(['one', 'two', 'three', 'tone', 'decay', 'fx']));
    expect(KNOWN.Sound).toContain('wave');
    expect(KNOWN.module).toContain('effects');
    expect(suggest('box.effects.')?.names).toEqual(['set', 'drive', 'lofi', 'echo', 'repeats', 'time']);
    expect(suggest('box.knobs.t')?.names).toEqual(['two', 'three', 'tone']);
  });

  it("turns the box's own words for a wrong setting into the same help", () => {
    // the exact text of lib/box/api.py (_no_setting)
    const said = (text: string) => explain(`  File "my_box.py", line 5, in crunch\nAttributeError: ${text}`);
    const ehco = said('effects has no setting called ehco. Try one of: set, drive, lofi, echo, repeats, time');
    expect(ehco.message).toBe('Line 5: The effects have no setting called ehco. Did you mean echo?');
    expect(ehco.fix).toEqual({ from: 'ehco', to: 'echo' });
    const sound = said('a sound has no setting called ptich. Try one of: pitch, decay, attack, tone, volume, fx');
    expect(sound.message).toBe('Line 5: A sound has no setting called ptich. Did you mean pitch?');
    expect(sound.fix).toEqual({ from: 'ptich', to: 'pitch' });
    const far = said('effects has no setting called wobblemaker. Try one of: set, drive, lofi');
    expect(far.message).toBe('Line 5: The effects have no setting called wobblemaker. Try one of: set, drive, lofi');
    expect(far.fix).toBeUndefined();
  });

  it('explains a setting name the box refuses to store (__slots__ on the pretend box)', () => {
    const said = (text: string) => explain(`  File "my_box.py", line 4, in hit\nAttributeError: ${text}`);
    expect(said("'Sound' object has no attribute 'cutoff' and no __dict__ for setting new attributes").message)
      .toBe('Line 4: A sound has no setting called cutoff.');
    expect(said("'Beat' object has no attribute 'bpm' and no __dict__ for setting new attributes").message)
      .toBe('Line 4: The beat has no setting called bpm.');
    expect(said("'Music' object has no attribute 'kee' and no __dict__ for setting new attributes").message)
      .toBe('Line 4: The music has no setting called kee. Did you mean key?');
  });

  it('does not guess wildly', () => {
    expect(closest('zzzzzz', ['tempo', 'swing'])).toBeNull();
  });
});

describe('AI hand-off', () => {
  const project = starter();

  it('builds a pack with the request, rules, code, project and API', () => {
    const pack = buildPack({ kind: 'code', request: 'shake to stop', code: STARTER_MY_BOX, facts: projectFacts(project) });
    expect(pack).toContain('shake to stop');
    expect(pack).toContain('ONE complete my_box.py');
    expect(pack).toContain('import box');
    expect(pack).toContain('Pads (0-15, 0 = bottom left): 0:kick');
    expect(pack).toContain('@box.on_pad');            // from docs/box-api.md
  });

  it('extracts the python block from a chatty reply', () => {
    const reply = 'Sure!\n```python\nimport box\n\n@box.on_shake\ndef s():\n    box.beat.stop()\n```\n- adds a shake hook';
    expect(extractBlock(reply)).toBe('import box\n\n@box.on_shake\ndef s():\n    box.beat.stop()\n');
    expect(extractBlock('no code here')).toBeNull();
  });

  it('diffs line by line', () => {
    const d = lineDiff('a\nb\nc\n', 'a\nc\nd\n');
    expect(d).toEqual([
      { type: 'same', text: 'a' },
      { type: 'del', text: 'b' },
      { type: 'same', text: 'c' },
      { type: 'add', text: 'd' },
    ]);
  });
});

describe('project and beat helpers', () => {
  it('starter project comes from the firmware folder', () => {
    const p = starter();
    expect(p.pads).toHaveLength(16);
    expect(Object.keys(p.sounds)).toContain('kick');
  });

  it('setPath copies and sets, creating optional leaf keys', () => {
    const p = starter();
    const q = setPath(p, 'sounds.kick.tone_hz', 2400);
    expect(q.sounds.kick.tone_hz).toBe(2400);
    expect(p.sounds.kick.tone_hz).toBeUndefined();
    expect(() => setPath(p, 'sounds.nope.pitch', 1)).toThrow();
  });

  it('toggles steps and counts them', () => {
    expect(toggleStep(undefined, 2)).toBe('..x.............');
    expect(toggleStep('..x.............', 2)).toBe('................');
    expect(countSteps({ a: 'x...x...', b: '....x...' })).toBe(3);
  });
});

describe('virtual box', () => {
  // Synth recipes written out here: the starter kit plays kit drums, which planVoices leaves to planKit.
  const kick: SoundRecipe = { wave: 'sine', pitch: 49, drop: { octaves: 1.6, ms: 45 }, decay_ms: 900, volume: 0.65 };
  const snare: SoundRecipe = { wave: 'sine', pitch: 180, decay_ms: 140, volume: 0.9, layer: { wave: 'noise', pitch: 5000, decay_ms: 190, volume: 1 } };
  const clap: SoundRecipe = { wave: 'noise', pitch: 1200, resonance: 1.5, decay_ms: 200, volume: 1 };

  it('plans a kick with a pitch drop and a snare with a noise layer', () => {
    const [k] = planVoices(kick);
    expect(k.startHz).toBeCloseTo(kick.pitch * 2 ** kick.drop!.octaves);
    expect(k.startHz).toBeGreaterThan(k.endHz * 2);           // a long fall into the boom
    expect(k.endHz).toBe(kick.pitch);
    const s = planVoices(snare);
    expect(s).toHaveLength(2);
    expect(s[1].type).toBe('noise');
  });

  it('plays noise through a band at its pitch, like the box, unless a tone is set', () => {
    const [c] = planVoices(clap);
    expect(c.bandpassHz).toBe(clap.pitch);
    expect(c.lowpassHz).toBeNull();
    expect(planVoices({ ...clap, tone_hz: 2000 })[0]).toMatchObject({ lowpassHz: 2000, bandpassHz: null });
    expect(planVoices({ ...clap, pitch: 15000 })[0].bandpassHz).toBe(NOISE_TOP);
    expect(planVoices(kick)[0].bandpassHz).toBeNull();
  });

  it('caps the tone and the noise band at 9,700 Hz, as the box does', () => {
    expect(NOISE_TOP).toBe(9700);
    expect(planVoices({ ...clap, tone_hz: 12000 })[0].lowpassHz).toBe(9700);
  });

  it('leaves a kit drum to the kit player', () => {
    expect(planVoices({ wave: 'kit', kit: 'kick', pitch: 50, decay_ms: 500, volume: 1 })).toEqual([]);
  });
});
