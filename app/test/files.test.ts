import { readFileSync } from 'node:fs';
import { upgradeProject } from '../src/project/upgrade';
import { describe, expect, it } from 'vitest';
import { acceptedCount, exportAiLog } from '../src/ai/aiLog';
import type { AiLogEntry } from '../src/ai/promptPack';
import { blankLogo, isBlank, isLit, isValidLogo, togglePixel } from '../src/project/logo';
import { exportProject, fileNameFor, importProject, missingClips, toBase64 } from '../src/project/projectFile';
import { forget, lastWorking, MAX_VERSIONS, remember } from '../src/project/history';
import { freshName, parseRecipe } from '../src/project/soundRecipe';
import { findTarget, isMapped, mappingFor } from '../src/project/options';
import { bakeVolume, BOX_RATE, clipFilesForBox, clipsForBox, decodeWav, encodeWav, normalise, prepareClip, resample, toBoxRate, trimSilence } from '../src/audio/wav';
import { parentFolders, writeFileScripts } from '../src/serial/rawRepl';
import { starter, starterCodeFor, starterFor, STARTER_MY_BOX } from '../src/project/starter';
import { encode, LinkParser } from '../src/serial/link';

const entry = (over: Partial<AiLogEntry> = {}): AiLogEntry => ({
  at: '2026-12-05T10:00:00.000Z', kind: 'code', request: 'stop the beat on shake', accepted: true, added: 4, removed: 1, ...over,
});

describe('AI log', () => {
  it('counts only accepted answers', () => {
    expect(acceptedCount([entry(), entry({ accepted: false }), entry()])).toBe(2);
  });

  it('exports a readable text with each question and what happened', () => {
    const text = exportAiLog('Team Rhythm', [entry(), entry({ kind: 'explain', accepted: false, request: '' })]);
    expect(text).toContain('AI log for Team Rhythm');
    expect(text).toContain('2 questions, 1 answers used');
    expect(text).toContain('Asked: stop the beat on shake');
    expect(text).toContain('Used the answer: 4 lines added, 1 removed.');
    expect(text).toContain('Read the explanation.');
    expect(text).toContain('Asked: (nothing written)');
  });
});

describe('pixel logo', () => {
  it('starts blank with 32 rows', () => {
    const logo = blankLogo();
    expect(logo).toHaveLength(32);
    expect(isBlank(logo)).toBe(true);
    expect(isValidLogo(logo)).toBe(true);
  });

  it('toggles a pixel on and off, including the left-most and right-most', () => {
    let logo = togglePixel(blankLogo(), 0, 5);
    expect(logo[5]).toBe(2 ** 31);
    expect(isLit(logo, 0, 5)).toBe(true);
    expect(isLit(logo, 1, 5)).toBe(false);
    logo = togglePixel(logo, 31, 5);
    expect(logo[5]).toBe(2 ** 31 + 1);
    logo = togglePixel(togglePixel(logo, 0, 5), 31, 5);
    expect(isBlank(logo)).toBe(true);
  });

  it('rejects shapes the box would refuse', () => {
    expect(isValidLogo([1, 2, 3])).toBe(false);
    expect(isValidLogo(Array(32).fill(-1))).toBe(false);
    expect(isValidLogo(Array(32).fill(2 ** 32))).toBe(false);
    expect(isValidLogo(null)).toBe(false);
  });
});

describe('project file', () => {
  it('round-trips project, code and AI log', () => {
    const text = exportProject(starter(), STARTER_MY_BOX, [entry()]);
    const result = importProject(text);
    expect(result.ok).toBe(true);
    if (result.ok) {
      expect(result.file.project).toEqual(upgradeProject(starter()));   // an import gains an empty brief
      expect(result.file.code).toBe(STARTER_MY_BOX);
      expect(result.file.aiLog).toHaveLength(1);
    }
  });

  it('gives a plain message for files that are not projects', () => {
    for (const bad of ['{nope', '{"hello": 1}', JSON.stringify({ kind: '313-studio-project', version: 9 }),
      JSON.stringify({ kind: '313-studio-project', version: 1, project: { format: 1 } })]) {
      const result = importProject(bad);
      expect(result.ok).toBe(false);
      if (!result.ok) expect(result.message.length).toBeGreaterThan(10);
    }
  });

  it('refuses a project the box could not boot from', () => {
    const wrap = (change: (p: any) => void) => {
      const project: any = JSON.parse(JSON.stringify(starter()));
      change(project);
      return JSON.stringify({ kind: '313-studio-project', version: 1, project, code: '', aiLog: [] });
    };
    const damaged: ((p: any) => void)[] = [
      (p) => { p.beat.current = 'abc'; }, (p) => { p.beat.tempo = 'fast'; }, (p) => { p.beat.swing = null; },
      (p) => { p.beat.current = 1.5; }, (p) => { p.beat.chain = 'a'; }, (p) => { p.beat.chain = [0, 'x']; },
      (p) => { p.beat.patterns = []; }, (p) => { p.beat.patterns = [5]; }, (p) => { p.beat.patterns = [{ kick: 7 }]; },
      (p) => { p.volume = 'loud'; }, (p) => { p.sounds = []; }, (p) => { p.sounds.kick = 5; },
      (p) => { p.pads[3] = 7; }, (p) => { p.knobs.tone = 5; }, (p) => { p.knobs.tone.min = 'a'; },
      (p) => { p.moves.tilt_x = null; }, (p) => { p.hand.distance = []; }, (p) => { p.fx = 3; }, (p) => { p.midi = null; },
    ];
    for (const change of damaged) expect(importProject(wrap(change)).ok).toBe(false);
    expect(importProject(wrap(() => {})).ok).toBe(true);
  });

  it('packs recorded clips into the file and brings them back', () => {
    const wav = encodeWav(new Float32Array(200).fill(0.3));
    const project = starter();
    project.sounds.mine = { wave: 'clip', pitch: 220, decay_ms: 1000, volume: 0.8, clip: 'mine.wav' };
    const text = exportProject(project, '', [], { mine: wav, unused: wav });
    const result = importProject(text);
    expect(result.ok).toBe(true);
    if (result.ok) {
      expect(Object.keys(result.clips)).toEqual(['mine']);
      expect(Array.from(result.clips.mine)).toEqual(Array.from(wav));
    }
  });

  it('leaves out clips with unsafe names, bad audio or too much of it', () => {
    const wav = encodeWav(new Float32Array(200).fill(0.3));
    const file = JSON.parse(exportProject(starter(), '', []));
    const b64 = (b: Uint8Array) => toBase64(b);
    file.clips = {
      '../evil': b64(wav), ok_one: b64(wav), notwav: b64(new Uint8Array(100)), huge: b64(new Uint8Array(300_000).fill(82)),
      broken: '%%%', number: 5,
    };
    const result = importProject(JSON.stringify(file));
    expect(result.ok && Object.keys(result.clips)).toEqual(['ok_one']);
  });

  it('leaves out a clip that says it runs at a damaged rate, or would grow too big, and keeps the rest', () => {
    const file = JSON.parse(exportProject(starter(), '', []));
    const good = encodeWav(new Float32Array(200).fill(0.3));
    const rate = (hz: number, n: number) => toBase64(encodeWav(new Float32Array(n).fill(0.3), hz));
    file.clips = { one_hz: rate(1, 90_000), zero: rate(0, 200), fast: rate(4e9, 200), slow: rate(4000, 90_000), good: toBase64(good) };
    const result = importProject(JSON.stringify(file));
    expect(result.ok && Object.keys(result.clips)).toEqual(['good']);
  });

  it('refuses a project whose kind of box is not text, and repairs one that was stored', () => {
    for (const personality of [null, 7, {}, [], { toString: 1 }]) {
      const file = JSON.parse(exportProject(starter(), '', []));
      file.project.personality = personality;
      expect(importProject(JSON.stringify(file)).ok).toBe(false);
      const stored = upgradeProject({ ...starter(), personality } as never);
      expect(stored.personality).toBe('beat_machine');
      expect(starterFor({ personality } as never).personality).toBe('beat_machine');
      expect(starterCodeFor({ personality } as never)).toBe(STARTER_MY_BOX);
    }
  });

  it('converts a 16 kHz clip from an older file to the rate the box plays', () => {
    const old = encodeWav(Float32Array.from({ length: 16000 }, (_, i) => Math.sin(i / 20) * 0.5), 16000);
    const file = JSON.parse(exportProject(starter(), '', []));
    file.clips = { old: toBase64(old) };
    const result = importProject(JSON.stringify(file));
    const clip = result.ok ? decodeWav(result.clips.old)! : null;
    expect(clip).toMatchObject({ rate: BOX_RATE, plain: true });
    expect(clip!.samples).toHaveLength(BOX_RATE);                      // one second is still one second
  });

  it('reads an older file that has no clips', () => {
    const file = JSON.parse(exportProject(starter(), '', []));
    delete file.clips;
    const result = importProject(JSON.stringify(file));
    expect(result.ok && result.clips).toEqual({});
  });

  it('names the recorded sounds whose audio the app does not hold', () => {
    const project = starter();
    project.sounds.mine = { wave: 'clip', pitch: 220, decay_ms: 1000, volume: 0.8, clip: 'mine.wav' };
    project.sounds.box_recording = { wave: 'clip', pitch: 220, decay_ms: 1000, volume: 0.8, clip: 'box_recording.wav' };
    expect(missingClips(project, { mine: new Uint8Array(1) })).toEqual(['box_recording']);
    expect(missingClips(starter(), {})).toEqual([]);
  });

  it('names the download after the project', () => {
    expect(fileNameFor({ ...starter(), name: 'Team Rhythm!' })).toBe('team-rhythm.313.json');
    expect(fileNameFor({ ...starter(), name: '???' })).toBe('my-box.313.json');
  });
});

describe('run history', () => {
  it('keeps the newest versions and skips repeats', () => {
    let h = remember([], 'a', 't1', 'beat_machine');
    h = remember(h, 'a', 't2', 'beat_machine');
    expect(h).toHaveLength(1);
    for (let i = 0; i < 15; i++) h = remember(h, `v${i}`, `t${i}`, 'beat_machine');
    expect(h).toHaveLength(MAX_VERSIONS);
    expect(lastWorking(h, 'beat_machine')?.code).toBe('v14');
    expect(lastWorking([], 'beat_machine')).toBeNull();
  });

  it('goes back to code that worked on this box, never on another one', () => {
    let h = remember([], 'drums', 't1', 'beat_machine');
    h = remember(h, 'late error', 't1', 'beat_machine');
    expect(forget(h, 'late error', 'melodic_synth')).toBe(h);
    h = forget(h, 'late error', 'beat_machine');                  // an error that came after the check
    h = remember(h, 'notes', 't2', 'melodic_synth');
    expect(lastWorking(h, 'beat_machine')?.code).toBe('drums');
    expect(lastWorking(h, 'melodic_synth')?.code).toBe('notes');
    expect(lastWorking(h, 'effects_box')).toBeNull();
    expect(remember(h, 'drums', 't3', 'beat_machine')).toBe(h);          // still the newest one for that box
    for (let i = 0; i < 15; i++) h = remember(h, `v${i}`, `t${i}`, 'melodic_synth');
    expect(lastWorking(h, 'beat_machine')?.code).toBe('drums');          // a busy second box does not push it out
    expect(h).toHaveLength(MAX_VERSIONS + 1);
  });

  it('reads a version from before the box was kept as the drum machine', () => {
    expect(lastWorking([{ at: 't', code: 'old' }], 'beat_machine')?.code).toBe('old');
    expect(lastWorking([{ at: 't', code: 'old' }], 'effects_box')).toBeNull();
  });
});

describe('describe a sound', () => {
  const reply = 'Here you go:\n```json\n{"wave":"square","pitch":110,"drop":{"octaves":2,"ms":60},"decay_ms":300,"tone_hz":2000,"volume":0.9}\n```\nBig and low.';

  it('reads a recipe out of an AI answer', () => {
    const r = parseRecipe(reply);
    expect(r.ok).toBe(true);
    if (r.ok) {
      expect(r.recipe.wave).toBe('square');
      expect(r.recipe.drop).toEqual({ octaves: 2, ms: 60 });
      expect(r.recipe.layer).toBeNull();
    }
  });

  it('pulls out-of-range numbers back in range', () => {
    const r = parseRecipe('{"wave":"sine","pitch":999999,"volume":5,"decay_ms":-3}');
    expect(r.ok && [r.recipe.pitch, r.recipe.volume, r.recipe.decay_ms]).toEqual([12000, 1, 5]);
  });

  it('refuses waves the box does not have and text that is not JSON', () => {
    expect(parseRecipe('{"wave":"clip","pitch":100}').ok).toBe(false);
    expect(parseRecipe('make it spooky').ok).toBe(false);
    expect(parseRecipe('[1,2]').ok).toBe(false);
  });

  it('keeps a layer and fixes its wave', () => {
    const r = parseRecipe('{"wave":"sine","layer":{"wave":"banjo","pitch":300}}');
    expect(r.ok && r.recipe.layer).toEqual({ wave: 'sine', pitch: 300, decay_ms: 200, volume: 0.5 });
  });

  it('finds a free name', () => {
    expect(freshName(['kick'])).toBe('my_sound');
    expect(freshName(['my_sound', 'my_sound_2'])).toBe('my_sound_3');
  });
});

describe('mapping options', () => {
  it('every target is one the box accepts', () => {
    for (const t of ['none', 'selected.pitch', 'all.tone_hz', 'all.decay_ms', 'all.attack_ms', 'fx.echo.mix', 'beat.tempo', 'volume']) expect(findTarget(t)).toBeDefined();
  });

  it('gives each target its own range, and tilt-on-pitch is in semitones', () => {
    expect(mappingFor('beat.tempo')).toEqual({ target: 'beat.tempo', min: 60, max: 180 });
    expect(mappingFor('selected.pitch', true)).toEqual({ target: 'selected.pitch', min: -12, max: 12 });
    expect(mappingFor('selected.pitch').max).toBe(880);
    expect(mappingFor('fx.crush').max).toBe(0.6);           // past this lo-fi is mostly noise
    expect(findTarget('all.volume')).toBeUndefined();        // the effects box has silent label pads
    expect(isMapped(mappingFor('none'))).toBe(false);
    expect(isMapped(mappingFor('volume'))).toBe(true);
  });
});

describe('recording to WAV', () => {
  const tone = (n: number, level = 0.5) => Float32Array.from({ length: n }, (_, i) => Math.sin(i / 5) * level);

  it('trims silence at both ends but keeps a cushion', () => {
    const quiet = new Float32Array(1000);
    const samples = new Float32Array([...quiet, ...tone(500), ...quiet]);
    const out = trimSilence(samples);
    expect(out.length).toBeLessThan(samples.length);
    expect(out.length).toBeGreaterThanOrEqual(500);
    expect(trimSilence(new Float32Array(100))).toHaveLength(0);
  });

  it('resamples to the right length', () => {
    expect(resample(tone(48000), 48000, 16000)).toHaveLength(16000);
    const same = tone(10);
    expect(resample(same, 16000, 16000)).toBe(same);
  });

  it('takes out what is too high for the new rate, so a hi-hat does not fold back as a whine', () => {
    const level = (hz: number) => {
      const out = resample(Float32Array.from({ length: 48000 }, (_, i) => Math.sin((2 * Math.PI * hz * i) / 48000)), 48000, BOX_RATE);
      expect(out).toHaveLength(BOX_RATE);
      return 10 * Math.log10((2 * out.reduce((sum, v) => sum + v * v, 0)) / out.length);
    };
    for (const hz of [100, 2000, 8000]) expect(Math.abs(level(hz))).toBeLessThan(0.5);
    for (const hz of [13000, 15000, 18000]) expect(level(hz)).toBeLessThan(-30);
  });

  it('levels the loudest sample to 0.9', () => {
    const out = normalise(tone(100, 0.1));
    expect(Math.max(...out.map(Math.abs))).toBeCloseTo(0.9, 5);
    expect(normalise(new Float32Array(4))).toEqual(new Float32Array(4));
  });

  it('writes a valid mono 16-bit header', () => {
    const wav = encodeWav(new Float32Array([0, 1, -1]), 16000);
    const view = new DataView(wav.buffer);
    expect(String.fromCharCode(...wav.slice(0, 4))).toBe('RIFF');
    expect(String.fromCharCode(...wav.slice(8, 12))).toBe('WAVE');
    expect(view.getUint16(22, true)).toBe(1);
    expect(view.getUint32(24, true)).toBe(16000);
    expect(view.getUint16(34, true)).toBe(16);
    expect(view.getUint32(40, true)).toBe(6);
    expect(wav.length).toBe(50);
    expect(view.getInt16(46, true)).toBe(32767);
    expect(view.getInt16(48, true)).toBe(-32768);
  });

  it('caps a long recording at two seconds', () => {
    const wav = prepareClip(tone(48000 * 5), 48000);
    expect(wav.length).toBe(44 + 22050 * 2 * 2);
  });
});

describe('recordings for the box', () => {
  const tone = (n: number) => Float32Array.from({ length: n }, (_, i) => Math.sin(i / 9) * 0.8);

  it('runs at the rate of the box mixer', () => {
    const py = readFileSync(new URL('../../firmware/CIRCUITPY/lib/box/audiobudget.py', import.meta.url), 'utf8');
    expect(py).toMatch(new RegExp(`^RATE = ${BOX_RATE}\\b`, 'm'));
  });

  it('reads back what it wrote', () => {
    const back = decodeWav(encodeWav(tone(300)))!;
    expect(back).toMatchObject({ rate: BOX_RATE, plain: true });
    back.samples.forEach((s, i) => expect(Math.abs(s - tone(300)[i])).toBeLessThan(1 / 16000));
  });

  it('reads a stereo file, a file with extra parts and an odd view, and refuses the rest', () => {
    const mono = encodeWav(new Float32Array([0.5, -0.5, 0.25, 0.25]), 44100);
    const stereo = mono.slice();
    new DataView(stereo.buffer).setUint16(22, 2, true);
    expect([...decodeWav(stereo)!.samples].map((s) => Math.round(s * 100) + 0)).toEqual([0, 25]);
    const extra = new Uint8Array([...mono.slice(0, 36), ...'LIST'.split('').map((c) => c.charCodeAt(0)), 2, 0, 0, 0, 1, 2, ...mono.slice(36)]);
    expect(decodeWav(extra)!.samples).toHaveLength(4);
    const shifted = new Uint8Array([9, ...mono]).subarray(1);
    expect(decodeWav(shifted)!.samples).toHaveLength(4);
    const float = mono.slice();
    new DataView(float.buffer).setUint16(20, 3, true);
    for (const bad of [float, new Uint8Array(10), new Uint8Array(100), mono.slice(0, 30)]) expect(decodeWav(bad)).toBeNull();
  });

  it('converts another rate once and leaves the right one alone', () => {
    const right = encodeWav(tone(100));
    expect(toBoxRate(right)).toBe(right);
    const old = toBoxRate(encodeWav(tone(16000), 16000));
    expect(decodeWav(old)!.samples).toHaveLength(BOX_RATE);
    expect(toBoxRate(old)).toBe(old);
    const notOurs = new Uint8Array(60).fill(7);
    for (const rate of [1, 500, 400_000]) {                            // a damaged header could ask for hours of sound
      const damaged = encodeWav(tone(100), rate);
      expect(decodeWav(damaged)).toBeNull();
      expect(toBoxRate(damaged)).toBe(damaged);
    }
    expect(toBoxRate(notOurs)).toBe(notOurs);
  });

  it('puts the volume of the sound into the file, because the box plays a file as loud as it is', () => {
    const wav = encodeWav(tone(400));
    expect(bakeVolume(wav, 1)).toBe(wav);
    const peak = (w: Uint8Array) => Math.max(...decodeWav(w)!.samples.map(Math.abs));
    expect(peak(bakeVolume(wav, 0.5))).toBeCloseTo(peak(wav) / 2, 3);
    expect(bakeVolume(wav, 0.5).length).toBe(wav.length);
    const clip = (name: string, volume: number) => ({ wave: 'clip' as const, pitch: 220, decay_ms: 1000, volume, clip: `${name}.wav` });
    const clips = { a: wav, b: wav, spare: wav };
    const out = clipsForBox({ one: clip('a', 0.25), two: clip('a', 0.5), three: clip('b', 1), kick: starter().sounds.kick }, clips);
    expect(peak(out.a)).toBeCloseTo(peak(wav) / 2, 3);                 // shared by two sounds: the louder one
    expect(out.b).toBe(wav);
    expect(out.spare).toBe(wav);
    expect(clips.a).toBe(wav);                                         // ours are not changed
    const files = clipFilesForBox({ one: clip('a', 0.25) }, { a: wav, b: wav });
    expect(files.map((f) => f.path)).toEqual(['/sounds/a.wav', '/sounds/b.wav']);
    expect(peak(files[0].data)).toBeCloseTo(peak(wav) / 4, 3);
    expect(files[1].data).toBe(wav);
  });
});

describe('saving into folders on the box', () => {
  it('lists the folders a file needs', () => {
    expect(parentFolders('/project.json')).toEqual([]);
    expect(parentFolders('/sounds/kick.wav')).toEqual(['/sounds']);
    expect(parentFolders('/a/b/c.txt')).toEqual(['/a', '/a/b']);
  });

  it('creates the folder before opening the file, and ignores "already exists"', () => {
    const first = writeFileScripts({ path: '/sounds/mine.wav', data: new Uint8Array([1, 2, 3]) })[0];
    expect(first).toContain('os.mkdir("/sounds")');
    expect(first).toContain('except OSError');
    expect(first.indexOf('os.mkdir')).toBeLessThan(first.indexOf('open('));
  });
});

describe('show the code for actions', () => {
  it('has a line of code for every action', async () => {
    const { ACTIONS, actionCode } = await import('../src/project/options');
    for (const a of ACTIONS) expect(actionCode(a.value).length).toBeGreaterThan(0);
    expect(actionCode('tempo_up')).toBe('box.beat.tempo += 5');
  });
});

describe('autocomplete', () => {
  it('suggests the top-level names after box.', async () => {
    const { suggest } = await import('../src/errors/completions');
    expect(suggest('    box.')?.names).toContain('beat');
    expect(suggest('box.be')).toEqual({ typed: 'be', names: ['beat'] });
  });

  it('suggests what each box object can do', async () => {
    const { suggest } = await import('../src/errors/completions');
    expect(suggest('box.beat.')?.names).toContain('next_pattern');
    expect(suggest('box.screen.te')?.names).toEqual(['text']);
    expect(suggest('x = box.motion.')?.names).toEqual(['tilt_x', 'tilt_y', 'shaking']);
    expect(suggest('box.sounds["kick"].')?.names).toContain('pitch');
  });

  it('suggests the reads of each add-on', async () => {
    const { suggest } = await import('../src/errors/completions');
    expect(suggest('d = box.addons["distance"].')?.names).toEqual(['mm']);
    expect(suggest("box.addons['weather'].h")).toEqual({ typed: 'h', names: ['humidity'] });
    expect(suggest('box.addons["toaster"].')).toBeNull();
    expect(suggest('box.addons["constructor"].')).toBeNull();
    expect(suggest('box.toString.')).toBeNull();
  });

  it('lists the same add-ons and reads in the panel, the cheat sheet and the autocomplete', async () => {
    const { ADDONS } = await import('../src/ui/Addons');
    const { KNOWN } = await import('../src/errors/friendly');
    const sheet = (await import('../../docs/box-api.md?raw')).default;
    for (const [id, , , read] of ADDONS) {
      const method = read.split('(')[0];
      expect(sheet).toContain(`box.addons["${id}"].${method}()`);
      expect(Object.values(KNOWN).some((names) => names.includes(method))).toBe(true);
    }
  });

  it('says nothing for other code', async () => {
    const { suggest } = await import('../src/errors/completions');
    expect(suggest('print(')).toBeNull();
    expect(suggest('box.nothing.')).toBeNull();
    expect(suggest('box.beat.zzz')?.names).toEqual([]);
  });
});

describe('big storage', () => {
  it('gives the fallback when IndexedDB is not there, and does not throw on save', async () => {
    const { loadBig, storeBig } = await import('../src/storage');
    expect(await loadBig('history', ['none'])).toEqual(['none']);
    await expect(storeBig('history', [])).resolves.toBeUndefined();
  });

  it('says so when IndexedDB is not there, so clips are not written over unread data', async () => {
    const { readBig, writeBig } = await import('../src/storage');
    expect(await readBig('clips')).toEqual({ ok: false });
    expect(await writeBig('clips', {})).toBe(false);
  });
});

describe('starting points', () => {
  it('has my_box.py code for every starting point on the Box panel', async () => {
    const { STARTING_CODE } = await import('../src/project/starter');
    const { STARTING_POINTS } = await import('../src/project/boxes');
    for (const { id } of STARTING_POINTS) expect(STARTING_CODE[id], id).toContain('import box');
  });
});

describe('box mic over the live link', () => {
  it('sends the record command and reads the reply', () => {
    expect(encode({ cmd: 'record', name: 'clap2' })).toBe('@313 {"cmd":"record","name":"clap2"}\n');
    const parsed = new LinkParser().feed('@313 {"recorded":"clap2","ok":true,"error":null}\n');
    expect(parsed.messages).toEqual([{ recorded: 'clap2', ok: true, error: null }]);
  });
});

describe('pretend box address', () => {
  it('accepts only this computer', async () => {
    const { simUrl } = await import('../src/serial/simUrl');
    expect(simUrl('?sim=ws://localhost:8313')).toBe('ws://localhost:8313');
    expect(simUrl('?sim=ws://127.0.0.1:8313/')).toBe('ws://127.0.0.1:8313/');
    for (const bad of ['', '?sim=ws://example.com:8313', '?sim=wss://localhost:8313', '?sim=ws://localhost.evil.com:80', '?sim=http://localhost:80']) {
      expect(simUrl(bad), bad).toBeNull();
    }
  });
});
