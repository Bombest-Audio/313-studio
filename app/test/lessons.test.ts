// The lessons in app/public/lessons are plain pages with no build step, so nothing else checks them. These tests keep
// the list of lessons, the files and the writing rules (CLAUDE.md) in step.
import { readFileSync } from 'node:fs';
import { describe, expect, it } from 'vitest';

const read = (name: string) => new TextDecoder().decode(readFileSync(new URL(`../public/lessons/${name}`, import.meta.url)));
const kit = read('lesson.js');
const pages = [...kit.matchAll(/\['([a-z-]+\.html)', '([^']+)'\]/g)].map((m) => m[1]);

describe('lessons', () => {
  it('lists both tracks and their demos', () => {
    expect(pages).toEqual(['index.html', 'team-kickoff.html', 'team-idea.html', 'team-sound.html', 'team-beat.html',
      'team-code.html', 'team-demo.html', 'beat-grid.html', 'mapping.html', 'hooks.html', 'make-it-yours.html',
      'advanced.html', 'path.html', 'pops.html', 'memory.html', 'shorter-cleanup.html', 'timing.html', 'four-ways.html',
      'detective.html']);
  });

  it.each(pages)('%s exists, has a title, the shared look and the nav', (name) => {
    const page = read(name);
    expect(page).toMatch(/<title>[^<]+<\/title>/);
    expect(page).toContain('<link rel="stylesheet" href="lesson.css">');
    expect(page).toContain('<script src="lesson.js"></script>');
    expect(page).toContain('id="topnav"');
    expect(page).toContain('id="pager"');
  });

  it.each([...pages, 'lesson.js', 'lesson.css'])('%s follows the writing rules', (name) => {
    const text = read(name).replace(/https?:\/\/[^\s"']+/g, '');   // web addresses are not words a student reads
    expect(text).not.toMatch(/[–—]/);                       // no en or em dashes
    expect(text).not.toMatch(/&[mn]dash;|\\u201[34]/);                    // nor spelled another way
    expect(text).not.toMatch(/Bombest|Raspberry|Adafruit|Waveshare|Anthropic|Google|OpenAI|Gemini|Claude|ChatGPT/i);   // no company or product names
  });

  const decks = ['kickoff.html', 'workshop-1.html', 'workshop-2.html', 'workshop-3.html', 'sprint.html', 'pitch.html', 'audio-loop.html'];

  it.each(decks)('deck %s: every slide has a label and notes, uses the deck kit and follows the writing rules', (name) => {
    const deck = read(`decks/${name}`);
    expect(deck).toContain('<link rel="stylesheet" href="deck.css">');
    expect(deck).toContain('<script src="deck-stage.js"></script>');
    const slides = [...deck.matchAll(/<section data-label="[^"]+"[\s\S]*?<\/section>/g)].map((m) => m[0]);
    expect(slides.length).toBeGreaterThanOrEqual(8);
    for (const slide of slides) expect(slide).toMatch(/<aside class="notes">[^<]+<\/aside>/);
    const text = deck.replace(/https?:\/\/[^\s"']+/g, '');
    expect(text).not.toMatch(/[–—]/);
    expect(text).not.toMatch(/Bombest|Raspberry|Adafruit|Waveshare|Anthropic|Google|OpenAI|Gemini|Claude|ChatGPT|Chrome[^b]/i);
    for (const [, href] of deck.matchAll(/href="(\.\.\/[a-z-]+\.html)"/g)) expect(pages).toContain(href.slice(3));
    for (const [, img] of deck.matchAll(/url\('\.\.\/img\/([a-z]+\.webp)'\)/g)) expect(() => read(`img/${img}`)).not.toThrow();
  });

  it('the lessons index links every deck', () => {
    for (const name of decks.slice(0, -1)) expect(read('index.html')).toContain(`href="decks/${name}"`);
    expect(read('index.html')).not.toContain('href="decks/audio-loop.html"');
    expect(read('advanced.html')).toContain('href="decks/audio-loop.html"');
    expect(read('decks/workshop-1.html')).not.toMatch(/href="\.\.\/(path|four-ways)\.html"/);
  });

  it.each(pages.filter((name) => name !== 'index.html' && !name.startsWith('team-')))('%s: the script loads and its model runs without a page', (name) => {
    // Each page keeps its model apart from its page code, which is skipped when there is no document.
    const scripts = [...read(name).matchAll(/<script>([\s\S]*?)<\/script>/g)].map((m) => m[1]);
    expect(scripts.length).toBe(1);
    expect(() => new Function(scripts[0])()).not.toThrow();
  });

  it('fits the guided audio lab in 25 minutes', () => {
    const guided = [...read('advanced.html').matchAll(/<li><b>(\d+) min\.<\/b>/g)].map((entry) => Number(entry[1]));
    const slides = [...read('decks/audio-loop.html').matchAll(/class="t">(\d+) min</g)].map((entry) => Number(entry[1]));
    expect(guided).toEqual([3, 6, 7, 6, 3]);
    expect(slides).toEqual(guided);
    expect(guided.reduce((sum, min) => sum + min, 0)).toBe(25);
  });

  it('applies the firmware cleanup margin to whole milliseconds', () => {
    const model = read('shorter-cleanup.html').match(/<script>([\s\S]*?)<\/script>/)![1];
    const { fits, verdictFor } = new Function(model + '\nreturn { fits, verdictFor };')();
    expect(fits(19.9, 23.2)).toBe(true);
    expect(fits(20, 23.2)).toBe(false);
    expect(fits(24.1, 23.2)).toBe(false);
    expect(verdictFor(null, 23.2)).toContain('did not try');
    expect(verdictFor(23.2, 23.2)).toContain('at least as long');
  });

  const model = (name: string, names: string) =>
    new Function(read(name).match(/<script>([\s\S]*?)<\/script>/)![1] + `\nreturn { ${names} };`)();

  it('times the beat grid like the sequencer: whole ms, swing rounded the way Python rounds', () => {
    const { stepMs, lateBy, stepTimes, countSteps, missionDone, STARTER } = model('beat-grid.html',
      'stepMs, lateBy, stepTimes, countSteps, missionDone, STARTER');
    expect(stepMs(120)).toBe(125);
    expect(lateBy(120, 0.25)).toBe(31);
    expect(lateBy(120, 0.5)).toBe(62);                       // round(62.5) is 62 in Python
    expect(stepTimes(120, 0, 4)).toEqual([0, 125, 250, 375]);
    expect(stepTimes(120, 0.25, 4)).toEqual([0, 156, 250, 406]);   // step 2 late, step 3 back on time
    const bar = stepTimes(130, 0.3, 17);
    expect(bar[16]).toBe(Math.round(16 * 15000 / 130));     // the carried ms add up: a bar does not drift
    expect(countSteps(STARTER)).toBe(14);
    expect(missionDone(STARTER)).toBe(false);                // the starter beat does not count
    expect(missionDone({ ...STARTER, kick: 'x...............' })).toBe(true);
    expect(missionDone({ kick: 'x.x.x.x.........', snare: '................', hat_closed: '................' })).toBe(false);
  });

  it('maps a knob and a tilt like lib/box/mapping.py', () => {
    const { scale, knobSetting, tiltValue, screenText } = model('mapping.html', 'scale, knobSetting, tiltValue, screenText');
    expect(scale(0.25, 200, 600)).toBe(300);
    expect(scale(0.25, 600, 200)).toBe(500);                 // lowest above highest: backwards
    expect(knobSetting(0.5, { min: 400, max: 9000 }, true)).toBe(4700);
    expect(knobSetting(1, { min: 400, max: 9000 }, true)).toBe(0);   // the top of a TONE knob: filter off
    expect(knobSetting(1, { min: 110, max: 440 }, false)).toBe(440);
    expect(tiltValue(0, { min: 400, max: 9000 })).toBe(4700);         // flat is the middle
    expect(tiltValue(1, { min: -12, max: 12 }, 220)).toBeCloseTo(440);  // 12 semitones up doubles the pitch
    expect(screenText('tone', 0)).toBe('TONE OFF');
    expect(screenText('tone', 2550)).toBe('TONE 2550HZ');
  });

  it('pauses only the hook that crashed, and the beat and other hooks keep going', () => {
    const { newBox, pass, runAgain } = model('hooks.html', 'newBox, pass, runAgain');
    const box = newBox();
    const first = pass(box, [{ kind: 'pad', n: 4 }], true, true);
    expect(first.hooks).toEqual([{ hook: 'hit', result: 'crashed' }]);
    expect(first.screen.text).toBe('ERR L6');
    expect(first.screen.paused).toBe(true);
    const next = pass(box, [{ kind: 'pad', n: 4 }, { kind: 'shake' }], true, true);
    expect(next.hooks).toEqual([{ hook: 'hit', result: 'paused' }, { hook: 'shaken', result: 'ran' }]);
    expect(box.step).toBe(1);                                // the beat played a step on both trips
    expect(box.tempo).toBe(125);
    pass(box, [], true, true); pass(box, [], true, true);
    expect(pass(box, [], true, true).timers).toBe('ran');    // every 0.5 s: the fourth trip after the first run
    runAgain(box);
    expect(pass(box, [{ kind: 'pad', n: 4 }], false, false).hooks).toEqual([{ hook: 'hit', result: 'ran' }]);
    expect(box.kick).toBe(80);
  });

  it('only links to lessons that exist', () => {
    for (const name of pages) {
      for (const [, target] of read(name).matchAll(/href="([a-z-]+\.html)"/g)) expect(pages).toContain(target);
    }
  });

  it('opens the lesson index from the page menu without replacing the studio tab', () => {
    const shell = readFileSync(new URL('../src/app.tsx', import.meta.url), 'utf8');
    const menu = shell.match(/<nav class="nav"[^>]*>([\s\S]*?)<\/nav>/)?.[1];
    const link = menu?.match(/<a\b[^>]*href="\/lessons\/index\.html"[^>]*>/)?.[0];
    expect(link).toContain('target="_blank"');
    expect(link).toMatch(/\brel="[^"]*\bnoopener\b/);
    expect(pages).toContain('index.html');
  });

  it('every idea on the menu starts from an ask that fits the "What do you want?" box', () => {
    const asks = [...read('make-it-yours.html').matchAll(/\['[A-Za-z ]+', [123], '[^']+', '(?:[^'\\]|\\.)+', '((?:[^'\\]|\\.)+)'\]/g)].map((m) => m[1]);
    expect(asks.length).toBe(20);
    for (const ask of asks) expect(ask.length).toBeLessThanOrEqual(1000);   // the Code page box stops at LIMITS.request
  });
});
