// The lessons in app/public/lessons are plain pages with no build step, so nothing else checks them. These tests keep
// the list of lessons, the files and the writing rules (CLAUDE.md) in step.
import { readFileSync } from 'node:fs';
import { describe, expect, it } from 'vitest';
import { BOXES } from '../src/project/boxes';
import { startingProject, STARTING_CODE } from '../src/project/starter';
import { briefOf } from '../src/project/brief';
import { importProject } from '../src/project/projectFile';
import { doneIds, MISSIONS, teamSoundOnPad } from '../src/missions/missions';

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

  // The decks someone who never saw the box can teach: a core path that fits its slot, then an Extra divider.
  const SLOTS: Record<string, { core: number; min: number }> = {
    'kickoff.html': { core: 4, min: 10 }, 'workshop-1.html': { core: 7, min: 25 }, 'workshop-2.html': { core: 7, min: 20 },
    'workshop-3.html': { core: 8, min: 20 }, 'sprint.html': { core: 5, min: 10 }, 'pitch.html': { core: 6, min: 15 },
  };
  const timed = Object.keys(SLOTS);
  const PARTS = ['TIME', 'SAY', 'DO', 'EXPECT', 'IF NOT', 'CUT'];
  // The parts and tools this event does not have. "power switch" is not on the box: the cable turns it on.
  const NOT_HERE = /sensor|tilt|batter(y|ies)|power switch|box mic|swipe|shake/i;

  const slidesOf = (name: string) => [...read(`decks/${name}`).matchAll(/<section data-label="[^"]+"[\s\S]*?<\/section>/g)].map((m) => m[0]);
  const dividerOf = (name: string) => slidesOf(name).findIndex((slide) => /^<section [^>]*\bdata-extra\b/.test(slide));
  const coreOf = (name: string) => slidesOf(name).slice(0, dividerOf(name));
  const minOf = (slide: string) => Number(slide.match(/^<section [^>]*\bdata-min="(\d+)"/)?.[1]);
  const notesOf = (slide: string) => slide.match(/<aside class="notes">([^<]+)<\/aside>/)![1]
    .split('\n').map((line) => line.trim()).filter(Boolean);
  const partOf = (slide: string, part: string) => notesOf(slide).find((line) => line.startsWith(`${part}: `))!.slice(part.length + 2);

  it.each(timed)('deck %s: the core path fits its slot, and the rest comes after the Extra slide', (name) => {
    const { core, min } = SLOTS[name];
    expect(read(`decks/${name}`)).toContain(`data-slot="${min}"`);
    expect(dividerOf(name)).toBe(core);
    expect(slidesOf(name).length).toBeGreaterThan(core + 1);
    expect(coreOf(name).reduce((sum, slide) => sum + minOf(slide), 0)).toBe(min);
    for (const slide of slidesOf(name).slice(core)) expect(slide).not.toMatch(/data-min=/);
  });

  it.each(timed)('deck %s: every core slide has the six note parts, in order', (name) => {
    for (const slide of coreOf(name)) {
      expect(notesOf(slide).map((line) => line.match(/^([A-Z ]+): \S/)?.[1])).toEqual(PARTS);
      expect(partOf(slide, 'TIME')).toBe(`${minOf(slide)} min`);
    }
  });

  it.each(timed)('deck %s: nothing on it needs a part this event does not have', (name) => {
    expect(slidesOf(name).join('\n')).not.toMatch(NOT_HERE);
    expect(coreOf(name).join('\n')).not.toMatch(/add-?on/i);
    expect(read(`decks/${name}`)).not.toMatch(/\bThomas\b/);
  });

  // Every "label" in what to do is copied from the app, so a rename there fails here.
  const appText = [...['Beat', 'Box', 'BriefFields', 'Code', 'Connect', 'Controls', 'Knobs', 'LogEntryForm', 'MappingEditor', 'Pads',
    'PanelView', 'PitchHelp', 'Screen', 'Sounds', 'Sparks', 'MissionsRail'].map((f) => `ui/${f}.tsx`), 'app.tsx', 'project/options.ts',
    'missions/missions.ts', 'project/boxes.ts'].map((f) => new TextDecoder().decode(readFileSync(new URL(`../src/${f}`, import.meta.url)))).join('\n');

  it.each(timed)('deck %s: the buttons and boxes it names are in the app', (name) => {
    for (const slide of coreOf(name)) {
      for (const part of ['DO', 'IF NOT']) {
        for (const [, label] of partOf(slide, part).matchAll(/"([^"]+)"/g)) expect(appText).toContain(label);
      }
    }
  });

  /** The words on a slide and in its notes, as sentences. */
  const sentences = (html: string) => html.replace(/<pre>[\s\S]*?<\/pre>/g, '').replace(/<br>/g, ' ')
    .replace(/<\/(p|li|h1|h2|b|span)>/g, '\n').replace(/<[^>]+>/g, '').replace(/&amp;nbsp;|&nbsp;/g, ' ')
    .split(/[.?!]["']?(?:\s|$)|\n/).map((line) => line.trim()).filter(Boolean);

  it.each([...timed.map((name) => `decks/${name}`), ...pages.filter((name) => name.startsWith('team-'))])('%s: every sentence is under 25 words', (name) => {
    const body = read(name).replace(/<head>[\s\S]*?<\/head>/, '');
    for (const sentence of sentences(body)) expect(sentence.split(/\s+/).length, sentence).toBeLessThan(25);
  });

  it('the schedule in docs/lessons.md gives each deck the same slot', () => {
    const plan = readFileSync(new URL('../../docs/lessons.md', import.meta.url), 'utf8');
    for (const [name, { core, min }] of Object.entries(SLOTS)) {
      const row = plan.split('\n').find((line) => line.startsWith('|') && line.includes(`decks/${name}`))!;
      const [, h1, m1, h2, m2] = row.match(/^\| (\d+):(\d+)-(\d+):(\d+) /)!.map(Number);
      expect((((h2 - h1) * 60 + m2 - m1) + 720) % 720).toBe(min);
      expect(row).toContain(`${core} core slides, ${min} min`);
    }
    expect(plan).not.toMatch(/\bThomas\b/);
  });

  it('the team pages take the same time as their slots', () => {
    const minutes = (name: string) => [...read(name).matchAll(/<b>(\d+) min\.<\/b>/g)].reduce((sum, m) => sum + Number(m[1]), 0);
    expect(minutes('team-kickoff.html')).toBe(SLOTS['kickoff.html'].min);
    expect(minutes('team-sound.html')).toBe(SLOTS['workshop-1.html'].min);
    expect(minutes('team-beat.html')).toBe(SLOTS['workshop-2.html'].min);
    expect(minutes('team-code.html')).toBe(SLOTS['workshop-3.html'].min);
    expect(minutes('team-demo.html')).toBe(SLOTS['sprint.html'].min + SLOTS['pitch.html'].min);
    for (const name of pages.filter((page) => page.startsWith('team-'))) expect(read(name)).not.toMatch(NOT_HERE);
  });

  it('uses one set of team role names', () => {
    const plan = readFileSync(new URL('../../docs/lessons.md', import.meta.url), 'utf8');
    for (const text of [plan, read('team-kickoff.html'), read('decks/kickoff.html')]) {
      for (const role of ['community lead', 'sound lead', 'tech lead', 'story lead']) expect(text.toLowerCase()).toContain(role);
    }
    for (const text of [plan, ...pages.map(read), ...timed.map((name) => read(`decks/${name}`))]) {
      expect(text).not.toMatch(/product lead|Community and product|Sound and beat\.|Box and code|Story and demo/i);
    }
  });

  it('the community card takes the same time everywhere', () => {
    const card = readFileSync(new URL('../../docs/community-card.md', import.meta.url), 'utf8');
    const slide = coreOf('kickoff.html').find((text) => text.includes('data-label="Community card"'))!;
    expect(minOf(slide)).toBe(5);
    expect(card).toContain('5 minutes');
    expect(read('team-kickoff.html')).toMatch(/<b>5 min\.<\/b>[^<]*card/);
  });

  it('paces a talk against the core slides', () => {
    let stage: any;
    const registry = { get: () => undefined, define: (_: string, element: unknown) => { stage = element; } };
    new Function('customElements', 'HTMLElement', read('decks/deck-stage.js'))(registry, class {});
    const mins = [1, 5, 4];
    expect(stage.pace(mins, 10, 1, 120)).toEqual({ left: 480, behind: 0 });      // inside its own minutes
    expect(stage.pace(mins, 10, 1, 30)).toEqual({ left: 570, behind: -30 });     // slide 2 half a minute early
    expect(stage.pace(mins, 10, 1, 420)).toEqual({ left: 180, behind: 60 });     // still on slide 2 at 7:00
    expect(stage.pace(mins, 10, 1, 370)).toEqual({ left: 230, behind: 0 });      // ten seconds is on time
    expect(stage.pace(mins, 10, 4, 630)).toEqual({ left: -30, behind: null });   // an extra slide has no plan
    expect([stage.clock(0), stage.clock(65), stage.clock(1500.9), stage.clock(-3)]).toEqual(['0:00', '1:05', '25:00', '0:00']);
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

  it.each(['mapping.html', 'hooks.html', 'make-it-yours.html'])('demo %s: nothing on it needs a part this event does not have', (name) => {
    expect(read(name)).not.toMatch(NOT_HERE);
    expect(read(name)).not.toMatch(/box\.(motion|hand|addons)|on_(swipe|shake|tap)\b|add-on|my hand|room light/i);
  });

  it('maps a knob like lib/box/mapping.py', () => {
    const { scale, knobSetting, screenText } = model('mapping.html', 'scale, knobSetting, screenText');
    expect(scale(0.25, 200, 600)).toBe(300);
    expect(scale(0.25, 600, 200)).toBe(500);                 // lowest above highest: backwards
    expect(knobSetting(0.5, { min: 400, max: 9000 }, true)).toBe(4700);
    expect(knobSetting(1, { min: 400, max: 9000 }, true)).toBe(0);   // the top of a TONE knob: filter off
    expect(knobSetting(1, { min: 110, max: 440 }, false)).toBe(440);
    expect(screenText('decay', 350)).toBe('DECAY 350MS');
    expect(screenText('pitch', 220)).toBe('PITCH 220HZ');
    expect(screenText('tone', 0)).toBe('TONE OFF');
    expect(screenText('tone', 2550)).toBe('TONE 2550HZ');
  });

  it('pauses only the hook that crashed, and the beat and other hooks keep going', () => {
    const { newBox, pass, runAgain } = model('hooks.html', 'newBox, pass, runAgain');
    const box = newBox();
    const first = pass(box, [{ n: 4 }], true, true);
    expect(first.hooks).toEqual([{ hook: 'hit', n: 4, result: 'crashed' }, { hook: 'faster', n: 4, result: 'ran' }]);
    expect(box.tempo).toBe(120);                             // faster ran, but its if line passed over pad 5
    expect(first.screen.text).toBe('ERR L6');
    expect(first.screen.paused).toBe(true);
    const next = pass(box, [{ n: 5 }], true, true);
    expect(next.hooks).toEqual([{ hook: 'hit', n: 5, result: 'paused' }, { hook: 'faster', n: 5, result: 'ran' }]);
    expect(box.step).toBe(1);                                // the beat played a step on both trips
    expect(box.tempo).toBe(125);
    pass(box, [], true, true); pass(box, [], true, true);
    expect(pass(box, [], true, true).timers).toBe('ran');    // every 0.5 s: the fourth trip after the first run
    runAgain(box);
    expect(pass(box, [{ n: 4 }], false, false).hooks[0]).toEqual({ hook: 'hit', n: 4, result: 'ran' });
    expect(box.kick).toBe(80);
  });

  const hostPages = ['index.html', 'fix-it.html', 'answers.html', 'cards.html', 'helper.html', 'reset.html', 'community-card.html'];

  it.each(hostPages)('host page %s follows the writing rules and links to pages that exist', (name) => {
    const page = read(`host/${name}`);
    expect(page).toContain('<link rel="stylesheet" href="host.css">');
    expect(page).not.toMatch(/[–—]/);
    expect(page).not.toMatch(/Bombest|Raspberry|Adafruit|Waveshare|Anthropic|Google|OpenAI|Gemini|Claude|ChatGPT|\bThomas\b/i);
    expect(page.replace(/<b>11<\/b>shaker/, '')).not.toMatch(NOT_HERE);     // the shaker is a drum
    for (const [, href] of page.matchAll(/href="([a-z-]+\.html)(?:#[a-z]+)?"/g)) expect(hostPages).toContain(href);
    for (const [, href] of page.matchAll(/href="\.\.\/decks\/([a-z0-9-]+\.html)"/g)) expect(decks).toContain(href);
    for (const [, file] of page.matchAll(/(?:src|href)="((?:key|files)\/[^"]+)"/g)) expect(() => readFileSync(new URL(`../public/lessons/host/${file}`, import.meta.url))).not.toThrow();
  });

  it('the box cards name the sounds each box really has on its pads', () => {
    const cards = read('host/cards.html').split('<section class="sheet">').slice(1);
    expect(cards).toHaveLength(8);                                       // a front and a back for each box
    BOXES.forEach((box, i) => {
      const pads = [...cards[2 * i].matchAll(/<td[^>]*><b>(\d+)<\/b>([^<]+)<\/td>/g)].map(([, n, name]) => [Number(n), name] as const);
      expect(pads.map(([n]) => n)).toEqual([13, 14, 15, 16, 9, 10, 11, 12, 5, 6, 7, 8, 1, 2, 3, 4]);
      for (const [n, name] of pads) expect(name.toLowerCase()).toMatch(new RegExp(`^${startingProject(box.id)!.pads[n - 1]!.replace(/_/g, ' ')}\\b`));
      expect(cards[2 * i]).toContain(`<span class="sign">${box.sign}</span>${box.title}`);
    });
  });

  it('the answer key has every mission, and its buttons are in the app', () => {
    const key = read('host/answers.html');
    for (const mission of MISSIONS) expect(key).toContain(`<span class="sign">${mission.id}</span>${mission.title}`);
    for (const label of ['No box right now? Use the virtual box', 'Pick your box', 'New sound from this one', 'Play here', 'Pitch of the selected sound', 'Play on box',
      "Copy prompt for your team's AI chat", 'Paste the answer here', 'Show the changes', 'Accept changes', 'Run on box', 'One person in it', 'Boot text', 'Pixel logo',
      'Demo lock', 'Save to box', 'Export project file', 'Export AI log']) {
      expect(key).toContain(label);
      expect(appText).toContain(label);
    }
    expect(appText).toContain('Import project file');                    // named on the run-the-day page
  });

  it('run the day has the same slots as the decks', () => {
    const day = read('host/index.html');
    const times: Record<string, string> = { 'kickoff.html': '9:30-9:40', 'workshop-1.html': '11:30-11:55', 'workshop-2.html': '11:55-12:15',
      'workshop-3.html': '12:15-12:35', 'sprint.html': '2:00-2:10', 'pitch.html': '5:15-5:30' };
    for (const [deck, time] of Object.entries(times)) expect(day).toContain(`<td>${time}</td><td><a href="../decks/${deck}">`);
  });

  it.each(['drum', 'synth', 'effects', 'game'].flatMap((box, i) => [1, 2, 3].map((n) => [box, n, BOXES[i].id] as const)))('catch-up file %s after workshop %i loads, and gives no team id, AI log or tick', (box, n, id) => {
    const result = importProject(read(`host/files/${box}-after-workshop-${n}.313.json`));
    expect(result.ok).toBe(true);
    if (!result.ok) return;
    const { project, code, aiLog } = result.file;
    const fresh = startingProject(id)!;
    expect(project.personality).toBe(id);
    expect(briefOf(project).team).toBe('');
    expect(briefOf(project).picked).toBe(true);                          // its card is marked, so mission 6 needs only the card lines
    expect(aiLog).toEqual([]);
    expect(teamSoundOnPad(project, fresh)).toBe(true);
    expect(project.pads[11]).toBe('my_sound');
    expect(project.pads.filter((pad, i) => i !== 11 && pad !== fresh.pads[i])).toEqual([]);
    expect(project.knobs.decay.target).toBe(n > 1 ? 'selected.pitch' : fresh.knobs.decay.target);
    expect(JSON.stringify(project.beat) !== JSON.stringify(fresh.beat)).toBe(n > 1);
    expect(code).toBe(n > 2 ? STARTING_CODE[id].replace('DROP!', 'HELLO') : STARTING_CODE[id]);
    const missions = { project, starter: fresh, code, starterCode: STARTING_CODE[id], padsSeen: [], knobTargets: {}, sensorMoved: false, sensors: [],
      soundSaved: false, hookRan: false, demoSaved: false, aiAnswersUsed: 0 };
    expect(doneIds(missions)).toEqual(n > 1 ? [3] : []);                  // the beat is there to hear, so mission 3 counts it
  });

  it('the kickoff clips are there', () => {
    const clips = [...read('decks/kickoff.html').matchAll(/data-clip="([a-z]+)"/g)].map((m) => m[1]);
    expect(clips).toEqual(['drum', 'synth', 'effects', 'game']);
    for (const clip of clips) expect(readFileSync(new URL(`../public/lessons/audio/${clip}.mp3`, import.meta.url)).length).toBeGreaterThan(50_000);
  });

  it('only links to lessons that exist', () => {
    for (const name of pages) {
      for (const [, target] of read(name).matchAll(/href="([a-z-]+\.html)"/g)) expect(pages).toContain(target);
    }
  });

  it('opens the lesson index from the page menu without replacing the studio tab', () => {
    const shell = readFileSync(new URL('../src/app.tsx', import.meta.url), 'utf8');
    const menu = shell.match(/<nav class="nav"[^>]*>([\s\S]*?)<\/nav>/)?.[1];
    const link = menu?.match(/<a\b[^>]*href="lessons\/index\.html"[^>]*>/)?.[0];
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
