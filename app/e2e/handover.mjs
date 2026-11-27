// What a team with few boxes will do, in real Chrome: get stuck in a loop on the virtual box, carry work from the virtual
// box to a real one, record on the box, and plug in a spare, an older box or one that holds another team's work. The "real"
// boxes are firmware/sim/serve.py (anyBox.py) behind a pretend USB port, so the app takes the same path as with a real box.
//   npm run build && node e2e/handover.mjs
import { spawn } from 'node:child_process';
import { mkdtempSync, readFileSync, rmSync, writeFileSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { join } from 'node:path';
import { chromium } from 'playwright-core';

const PORT = Number(process.env.STUDIO_TEST_PORT ?? 8796);
const BOX = Number(process.env.BOX_TEST_PORT ?? 8317);
const DIR = mkdtempSync(join(tmpdir(), '313-handover-'));
const PROJECT_FILE = join(DIR, 'project.json');          // what the next box to be plugged in holds (anyBox.py)
const start = (cmd, args, ready, env = {}) => new Promise((resolve, reject) => {
  const child = spawn(cmd, args, { stdio: ['ignore', 'pipe', 'inherit'], env: { ...process.env, PYTHONUNBUFFERED: '1', ...env } });
  child.stdout.on('data', (d) => String(d).includes(ready) && resolve(child));
  child.on('exit', (code) => reject(new Error(`${cmd} stopped (${code})`)));
});
const server = await start(process.execPath, ['node_modules/vite/bin/vite.js', 'preview', '--port', String(PORT), '--strictPort', '--host', 'localhost'], String(PORT));
const box = await start('python3', ['e2e/anyBox.py'], String(BOX), { PORT: String(BOX), PROJECT_FILE });

const browser = await chromium.launch({ channel: 'chrome', args: ['--disable-crashpad-for-testing'] });
const page = await (await browser.newContext({ viewport: { width: 1366, height: 768 } })).newPage();
const problems = [];
page.on('pageerror', (e) => problems.push(e.message));
let questions = 0;
page.on('dialog', (d) => { questions++; return d.accept(); });
// localStorage 'test:mute' makes the box never answer a dump.
await page.addInitScript((port) => {
  Object.defineProperty(navigator, 'serial', { configurable: true, value: {
    getPorts: async () => [],
    requestPort: async () => {
      let ws;
      return {
        async open() {
          ws = new WebSocket(`ws://localhost:${port}`);
          await new Promise((ok, no) => { ws.onopen = ok; ws.onerror = () => no(new Error('no box')); });
          window.__sent = [];
          window.__got = '';
          ws.addEventListener('message', (e) => { window.__got += e.data; });
          window.__box = ws;
          this.readable = new ReadableStream({ start(c) { ws.onmessage = (e) => c.enqueue(new TextEncoder().encode(e.data)); ws.onclose = () => { try { c.close(); } catch { /* cancelled */ } }; } });
          const dec = new TextDecoder();
          this.writable = new WritableStream({ write(b) {
            const text = dec.decode(b);
            window.__sent.push(text);
            if (text.includes('project.json') && localStorage.getItem('test:drop') === 'yes') return;
            if (text.includes('"cmd":"dump"') && localStorage.getItem('test:mute') === 'yes') return;
            ws.send(text);
          } });
        },
        async close() { ws.close(); },
      };
    },
  } });
}, BOX);

const button = (name) => page.getByRole('button', { name, exact: typeof name === 'string' });
const open = (name) => page.locator('nav.nav').getByRole('button', { name, exact: true }).click();
const check = (ok, text) => {
  if (!ok) throw new Error(text);
  console.log('ok: ' + text);
};
const project = () => page.evaluate(() => JSON.parse(localStorage.getItem('313studio:project')));
const save = async () => {
  await button('Save to box').click();
  await page.waitForTimeout(6000);
};
const note = "This box has another team's work. Press Save to box to put yours on it.";
const says = (text) => page.locator('main').getByText(text).isVisible();
/** Unplug, and plug in a box that holds this project, this broken text, or (null) nothing from any team. */
const plugIn = async (holds, mute = false) => {
  if (holds === null) rmSync(PROJECT_FILE, { force: true });
  else writeFileSync(PROJECT_FILE, typeof holds === 'string' ? holds : JSON.stringify(holds));
  await page.evaluate((m) => localStorage.setItem('test:mute', m), mute ? 'yes' : 'no');
  await page.reload();
  await button('Connect my box').click();
  await page.locator('.shell').waitFor();
  await page.waitForTimeout(3500);
};
const fresh = JSON.parse(readFileSync(new URL('../../firmware/CIRCUITPY/project.json', import.meta.url), 'utf8'));
/** A box another team saved to. Its tempo is 77, so a test can tell whose beat was kept. */
const theirs = {
  ...fresh, name: 'The other team', brief: { team: 'them5678', save: 'save5678' }, pads: ['theirs', ...fresh.pads.slice(1)],
  sounds: { ...fresh.sounds, theirs: { wave: 'saw', pitch: 222, decay_ms: 200, volume: 0.5 } }, beat: { ...fresh.beat, tempo: 77 },
};
/** A Chromebook nobody used yet. */
const newChromebook = async () => {
  await page.goto('about:blank');
  await page.context().clearCookies();
  await page.goto(`http://localhost:${PORT}/sw.js`);        // the same site with no app running, so nothing is stored again
  await page.evaluate(() => localStorage.clear());
  await page.goto(`http://localhost:${PORT}/`);
};
const card = (title) => page.getByRole('group', { name: 'Pick your box', exact: true }).locator('button').filter({ hasText: title });
const earned = () => page.evaluate(() => JSON.parse(localStorage.getItem('313studio:missions_earned') ?? '[]'));
const rest = () => page.mouse.move(5, 5);                   // the mouse off the Beat page's squares
/** What is on the plugged-in box now. */
const boxProject = async () => {
  await page.evaluate(() => { window.__got = ''; window.__box.send('@313 {"cmd":"dump"}\n'); });
  await page.waitForFunction(() => /@313 \{"project"[^\n]*\n/.test(window.__got), null, { timeout: 5000 });
  return page.evaluate(() => JSON.parse(window.__got.match(/@313 (\{"project"[^\n]*)\n/)[1]).project);
};
const typeCode = async (text) => {
  await page.locator('.cm-content').click();
  await page.keyboard.press('ControlOrMeta+a');
  await page.keyboard.insertText(text);
};

try {
  await page.goto(`http://localhost:${PORT}/`);
  await button('No box right now? Use the virtual box').click();
  await page.locator('.shell').waitFor({ timeout: 60_000 });
  const worker = page.workers().find((entry) => entry.url().startsWith('blob:null/'));
  check(!!worker, 'the virtual box runs in a worker with an opaque origin');
  const blocked = await worker.evaluate((url) => new Promise((resolve) => {
    const timer = setTimeout(() => resolve(false), 5000);
    self.addEventListener('securitypolicyviolation', (event) => {
      if (event.effectiveDirective !== 'connect-src' || !event.blockedURI.startsWith(new URL(url).origin)) return;
      clearTimeout(timer);
      resolve(true);
    }, { once: true });
    const request = new XMLHttpRequest();
    request.open('GET', url);
    request.send();
  }), `http://localhost:${PORT}/sw.js`);
  check(blocked, 'the browser blocks worker network requests while online');
  await page.waitForTimeout(3500);

  await open('Code');
  await typeCode('import box\n\n@box.on_start\ndef go():\n    while True:\n        pass\n');
  await button('Run on box').click();
  await page.getByText(/your code got stuck/i).first().waitFor({ timeout: 30_000 });
  check(true, 'a loop that never ends says so');
  await page.waitForTimeout(4000);
  await open('Play');
  await page.locator('[aria-label^="Pad 1:"]').first().dispatchEvent('pointerdown', { pointerId: 1 });
  await page.locator('[aria-label^="Pad 1:"]').first().dispatchEvent('pointerup', { pointerId: 1 });
  await page.getByText('Pad 1 · kick').waitFor({ timeout: 5000 });
  check(true, 'and the box plays again');
  await open('Code');
  await typeCode('import box\n\n@box.on_pad\ndef hit(n):\n    box.screen.text("MINE")\n');
  await button('Run on box').click();
  await page.waitForTimeout(7000);

  await open('Sounds');
  await button('New sound from this one').click();
  await page.getByRole('heading', { name: 'my sound' }).waitFor();
  await page.locator('.slider input[type=range]').first().fill('12');      // the starter kick is a kit drum: pitch is in half steps
  await open('Controls');
  await page.locator('.soundlist').getByRole('button', { name: 'my sound', exact: true }).click();
  await open('Beat');
  await page.locator('button[aria-label="my_sound, step 2"]').click();        // a row of a sound the box does not have yet
  await page.locator('button[aria-label="snare, step 2"]').click();
  await save();
  let p = await project();
  check(p.pads[0] === 'my_sound' && p.sounds.my_sound.pitch === 99.54, 'a new sound keeps its changes and its pad on the virtual box');
  check(p.beat.patterns[0].snare[1] === 'x' && p.beat.patterns[0].my_sound[1] === 'x', 'the beat is kept, with the new sound in it');
  const before = JSON.stringify(p.beat.patterns);

  await page.reload();
  await button('Connect my box').click();
  await page.locator('.shell').waitFor();
  await page.getByText('Your virtual box work is here.').waitFor({ timeout: 5000 });
  check(true, 'a real box after the virtual one says the work is waiting');
  await page.waitForTimeout(3500);
  await save();
  p = await project();
  check(JSON.stringify(p.beat.patterns) === before, 'the real box gets our beat, not the other way round');
  check(!(await page.getByText('Your virtual box work is here.').isVisible()), 'and the note goes away');

  await open('Sounds');
  await button('New sound from this one').click();
  await page.getByRole('heading', { name: 'my sound 2' }).waitFor();
  await page.locator('.slider input[type=range]').first().fill('-5');
  await open('Controls');
  await page.locator('.pads button').nth(5).click();
  await page.locator('.soundlist').getByRole('button', { name: 'my sound 2', exact: true }).click();
  await page.waitForTimeout(1000);
  await save();
  p = await project();
  check(p.sounds.my_sound_2?.pitch === 37.28 && p.pads.includes('my_sound_2'), 'a new sound goes on a pad of a real box');
  await page.locator('li[aria-label="Mission 2: Your sound, done"]').waitFor({ timeout: 5000 });
  check(true, 'mission 2 ticks on a real box');
  const ours = p.brief.team;
  check(/^[A-Za-z0-9]{8}$/.test(ours), 'saving made a team id');
  check((await boxProject()).brief.team === ours, 'and the box carries it');
  check(!(await says(note)), 'our own work is not another team');
  check(await says('This box needs an update. Tell a helper.') === (await page.locator('.pill.ok').innerText()).includes('engine 0.1'),
    'the update warning shows only on an old engine');

  // A second pattern made on the box: the Beat page goes where the box is, but not under a hand.
  const toBox = (message) => page.evaluate((m) => window.__box.send(`@313 ${JSON.stringify(m)}\n`), message);
  const hit = async (pad, ms) => {
    await toBox({ hand: { pad, on: true } });
    await page.waitForTimeout(60);
    await toBox({ hand: { pad, on: false } });
    await page.waitForTimeout(ms);
  };
  const key = (name, on) => toBox({ hand: { key: name, on } });
  const square = (name) => page.locator(`button[aria-label="${name}"]`);
  await toBox({ set: 'beat.patterns.1.clap', v: 'x...............' });
  await toBox({ set: 'beat.current', v: 1 });
  await open('Beat');
  await rest();
  await button('Play on box').click();
  await page.getByText('Pattern 2 of 2').waitFor({ timeout: 5000 });
  check(await square('Pattern 2, clap, step 1').getAttribute('aria-pressed') === 'true', 'the Beat page shows the pattern the box is on, with what is in it');
  check(await page.getByRole('status').filter({ hasText: 'Pattern 2 of 2' }).isVisible(), 'and says which one it is');
  await square('Pattern 2, clap, step 9').hover();
  await toBox({ set: 'beat.current', v: 0 });
  await page.waitForTimeout(6000);
  check(await says('Pattern 2 of 2') && await says('The box is on pattern 1.'), 'the pattern stays while the mouse is over the squares, before any click');
  await page.mouse.down();
  await page.mouse.up();
  await rest();
  await page.waitForTimeout(1500);
  check(await says('Pattern 2 of 2'), 'and for a moment after a click');
  await page.getByText('Pattern 1 of 2').waitFor({ timeout: 5000 });
  check((await boxProject()).beat.patterns[1].clap === 'x.......x.......', 'the click reached that pattern on the box');
  await page.locator('button[aria-label="Faster"]').focus();
  for (let i = 0; i < 2; i++) await page.keyboard.press('Tab');       // past Swing, to the first square
  check(await page.evaluate(() => document.activeElement.getAttribute('aria-label')?.startsWith('Pattern 1, ')), 'the keyboard is on a square');
  await toBox({ set: 'beat.current', v: 1 });
  await page.waitForTimeout(2500);
  check(await says('Pattern 1 of 2'), 'the pattern stays under the keyboard too');
  await page.keyboard.press('Shift+Tab');
  await page.getByText('Pattern 2 of 2').waitFor({ timeout: 5000 });
  check(true, 'then it follows the box again');

  // Recorded on the box with LIVE: the page takes it, and a click on the page adds to it.
  await key('LIVE', true);
  for (let i = 0; i < 10; i++) await hit(1, 200);
  await key('LIVE', false);
  await square('Pattern 2, snare, step 1').click();                    // at once: the page may not have the row yet
  await page.waitForTimeout(1500);
  const hits = (row) => [...row].filter((c) => c === 'x').length;
  const kept = (await project()).beat.patterns[1].snare;              // the page first: asking the box would bring it up to date
  check(hits(kept) >= 4, 'one click on the page keeps the row recorded on the box');
  check((await boxProject()).beat.patterns[1].snare === kept, 'and the box and the page have the same row');
  await rest();
  await key('LIVE', true);
  for (let i = 0; i < 6; i++) await hit(2, 200);
  await key('LIVE', false);
  await page.waitForTimeout(4500);
  const shownBeat = JSON.stringify((await project()).beat.patterns);
  check(shownBeat === JSON.stringify((await boxProject()).beat.patterns), 'with no click the page has it a moment later');
  await button('Stop').click();
  await page.waitForTimeout(1500);
  await page.getByText('Pattern 2 of 2').waitFor({ timeout: 5000 });
  await toBox({ set: 'beat.current', v: 0 });
  await page.waitForTimeout(200);
  await key('PATTERN', true);
  await hit(1, 100);
  await key('PATTERN', false);
  await key('PATTERN', true);
  await hit(0, 100);
  await key('PATTERN', false);
  await page.getByText('Pattern 1 of 2').waitFor({ timeout: 5000 });
  check(true, 'with the beat stopped the Beat page follows a pattern picked on the box');
  await key('PATTERN', true);
  await hit(1, 100);
  await key('PATTERN', false);
  await page.getByText('Pattern 2 of 2').waitFor({ timeout: 5000 });

  // Our own box again, with a beat made on it and saved there before it was plugged in.
  await save();
  const own = await boxProject();
  check(/^[a-z0-9]{8}$/.test(own.brief.save), 'the box carries the id of the save');
  own.beat.patterns[0].snare = 'xxxxxxxxxxxxxxxx';
  await plugIn(own);
  check(!(await says('Press Save to box')) && (await project()).beat.patterns[0].snare === 'xxxxxxxxxxxxxxxx', 'our own box gives the page its beat, with nothing to say');
  await save();
  const newer = await boxProject();
  check(newer.beat.patterns[0].snare === 'xxxxxxxxxxxxxxxx' && newer.brief.save !== own.brief.save, 'and Save to box keeps it');

  // Our own box lost power, or restarted, before the beat was saved: it is older than the page, and the page keeps its beat.
  const disk = await boxProject();
  const clap = (b) => b.beat.patterns.map((p) => p.clap ?? '................').join();
  await open('Beat');
  for (const step of [2, 3, 6]) await page.locator(`button[aria-label$="clap, step ${step}"]`).first().click();
  await button('Faster').click();
  await page.waitForTimeout(1000);
  const edited = (await project()).beat;
  check(edited.tempo === disk.beat.tempo + 5 && clap({ beat: edited }) !== clap(disk), 'a beat edit that was not saved');
  await plugIn(disk);
  check((await project()).beat.tempo === edited.tempo && clap(await project()) === clap({ beat: edited }), 'plugging our own box in again keeps it on the page');
  const again = await boxProject();
  check(again.beat.tempo === edited.tempo && clap(again) === clap({ beat: edited }), 'and puts it back on the box');
  await open('Beat');
  await page.locator('button[aria-label$="clap, step 8"]').first().click();
  await page.waitForTimeout(500);
  const ran = (await project()).beat;
  await open('Code');
  await button('Run on box').click();
  await page.waitForTimeout(7000);
  check(clap(await boxProject()) === clap({ beat: ran }), 'Run keeps a beat that was not saved');
  await save();
  check(clap(await project()) === clap({ beat: ran }) && clap(await boxProject()) === clap({ beat: ran }), 'and so does Save to box after it');
  await open('Beat');
  await page.locator('button[aria-label$="clap, step 10"]').first().click();
  await page.waitForTimeout(500);
  const tried = (await project()).beat;
  await page.evaluate(() => localStorage.setItem('test:drop', 'yes'));
  await button('Save to box').click();
  await page.getByText('Save to box failed').first().waitFor({ timeout: 40_000 });
  await page.evaluate(() => localStorage.setItem('test:drop', 'no'));
  await page.waitForTimeout(6000);
  check(clap(await project()) === clap({ beat: tried }), 'a save that broke off leaves the page its beat');
  await save();
  check(clap(await project()) === clap({ beat: tried }) && clap(await boxProject()) === clap({ beat: tried }), 'and the next try writes it');
  // Changed on both sides since the save: the page keeps its own and says so.
  const both = await boxProject();
  both.beat.tempo = 91;
  await open('Beat');
  await page.locator('button[aria-label$="clap, step 12"]').first().click();
  await page.waitForTimeout(500);
  const mine = (await project()).beat;
  await plugIn(both);
  check(clap(await project()) === clap({ beat: mine }) && await says('Your newest work is here.'), 'changed on both sides: the page keeps its beat and says to save');
  await save();
  check((await boxProject()).beat.tempo === mine.tempo, 'and Save to box writes it');

  // A spare, a box that lost its project, and our own older box: our work wins, and the page says so first.
  const NONE = 'This box does not have your work yet. Press Save to box to put it on.';
  const COPY = 'This box has a different copy of your work. Press Save to box to put this one on it.';
  const ourBeat = JSON.stringify((await project()).beat);
  const ours2 = async (what) => {
    check(JSON.stringify((await project()).beat) === ourBeat && JSON.stringify((await boxProject()).beat.patterns) === JSON.stringify(JSON.parse(ourBeat).patterns), what);
  };
  await plugIn(null);
  check(await says(NONE), 'a spare says it does not have our work');
  await save();
  await ours2('Save to box puts our beat on the spare');
  check(!(await says(NONE)) && (await boxProject()).brief.team === ours, 'and it is our box now');
  await plugIn('{"cut sho');
  check(await says(NONE), 'a box that lost its project says the same');
  await save();
  await ours2('and Save to box puts our beat back');
  await plugIn(own);
  check(await says(COPY), 'our box with an older save says so');
  await save();
  await ours2('and Save to box updates it');

  // A box that holds another team's work.
  await plugIn(theirs);
  check(await says(note), 'a box with another team says so');
  check((await boxProject()).brief.team === 'them5678', 'and nothing is written to it yet');
  const last = await project();
  await open('Box');
  await page.getByLabel('Team or product name', { exact: true }).fill('Rhythm');
  check(await page.evaluate(() => localStorage.getItem('313studio:project_replaced')) !== 'true', 'a name typed here does not set our beat over our own box');
  await open('Beat');
  await page.locator('button[aria-label$="snare, step 4"]').click();
  check(await page.evaluate(() => localStorage.getItem('313studio:project_replaced')) === 'true', 'a beat change does');
  check(!(await page.evaluate(() => window.__sent.some((text) => text.includes('"set"')))), 'changes here are not sent to their box');
  await save();
  const onBox = await boxProject();
  check(onBox.brief.team === ours && onBox.sounds.my_sound.pitch === 99.54 && !onBox.sounds.theirs, 'Save to box puts our project on it');
  check(onBox.beat.tempo === last.beat.tempo && JSON.stringify(onBox.beat.patterns) === JSON.stringify((await project()).beat.patterns) && JSON.stringify(onBox.beat) !== JSON.stringify(last.beat), 'with our beat, not theirs');
  check(!(await says(note)), 'and the note goes away');
  check(await page.locator('li[aria-label="Mission 2: Your sound, done"]').isVisible(), 'earned missions stay');

  // The same, when the box never answers the question it is asked on connect: the save asks again, and warns first.
  await plugIn(theirs, true);
  check(!(await says(note)), 'a box that does not answer is not called another team');
  const sentAny = (bit) => page.evaluate((b) => window.__sent.some((text) => text.includes(b)), bit);
  await open('Beat');
  await button('Faster').click();
  await page.locator('button[aria-label$="snare, step 6"]').click();
  await page.waitForTimeout(2000);
  check(!(await sentAny('"set"')), 'a change waits while the box has not said whose work it holds');
  await open('Code');
  await button('Run on box').click();
  await page.getByRole('alert').getByText('Run failed: the box did not say whose work it has.').waitFor({ timeout: 5000 });
  check(!(await sentAny('\u0003')) && !(await sentAny('\u0001')), 'Run stops nothing and writes nothing on a box that has not said');
  await plugIn(theirs, true);
  await save();
  await page.getByRole('alert').getByText('the box did not say whose work it has. Press Save to box again to put yours on it.').waitFor({ timeout: 5000 });
  check(!(await sentAny('\u0003')), 'with no answer Save to box says so, and writes nothing');
  await page.evaluate(() => localStorage.setItem('test:mute', 'no'));
  await save();
  check(await says(note) && (await boxProject()).brief.team === 'them5678', 'when it answers at last, the first press warns and writes nothing');
  await save();
  check(!(await says(note)), 'the second press puts ours on it');          // what it holds is checked below: asking it now would tell the page too

  // A box of ours that is slow to say so: what was changed meanwhile reaches it once it does.
  const slowBox = await boxProject();
  await plugIn(slowBox, true);
  await open('Beat');
  await button('Faster').click();
  await page.waitForTimeout(1700);
  check(!(await sentAny('"set"')), 'a change waits for our own slow box too');
  await page.evaluate(() => localStorage.setItem('test:mute', 'no'));
  await button('Faster').click();
  await page.waitForTimeout(1500);
  const tempo = (await project()).beat.tempo;
  check(tempo === slowBox.beat.tempo + 10 && (await boxProject()).beat.tempo === tempo, 'and reaches it when the box answers');
  await plugIn(theirs);
  await open('Code');
  await button('Run on box').click();
  await page.waitForTimeout(6000);
  check((await boxProject()).brief.team === ours, 'Run on a box the page says is another team\'s puts our whole project on it');
  await plugIn(theirs, true);
  await page.evaluate(() => localStorage.setItem('test:mute', 'no'));
  await save();
  await save();

  // Their file on our Chromebook: we stay us.
  await open('Box');
  const file = JSON.stringify({ kind: '313-studio-project', version: 1, project: theirs, code: 'import box\n', aiLog: [], clips: {} });
  await page.locator('input[type=file]').setInputFiles({ name: 'theirs.313.json', mimeType: 'application/json', buffer: Buffer.from(file) });
  await page.getByText('Your newest work is here.').waitFor({ timeout: 5000 });
  await page.waitForTimeout(500);                           // until it is stored
  check((await project()).sounds.theirs && (await project()).brief.team === ours, 'importing their file keeps our team id');
  check(!(await says(note)), 'and the box we just saved to stays ours');
  check((await boxProject()).brief.team === ours, 'as it says itself');
  await plugIn(theirs);
  check(await says(note), 'so their box is still theirs');
  await page.reload();
  await button('No box right now? Use the virtual box').click();
  await page.locator('.shell').waitFor({ timeout: 60_000 });
  await page.waitForTimeout(3500);
  check(!(await says(note)) && !(await says(NONE)), 'the virtual box is never another team');

  // New Chromebooks. A replacement first meets its own team's box, then imports its file.
  await newChromebook();
  await plugIn(theirs);
  check(await says(note), 'a Chromebook with no id takes a box with work for another team');
  await open('Box');
  await page.locator('input[type=file]').setInputFiles({ name: 'ours.313.json', mimeType: 'application/json', buffer: Buffer.from(file) });
  await page.getByText('Your newest work is here.').waitFor({ timeout: 5000 });
  await page.waitForTimeout(500);                           // until it is stored
  check(!(await says(note)) && (await project()).brief.team === 'them5678', 'after importing the same team\'s file, the box is its own');

  // A Chromebook that never saved: the box loses power, and the page keeps its beat.
  await newChromebook();
  await plugIn(null);
  await open('Beat');
  await page.locator('button[aria-label$="clap, step 2"]').first().click();
  await page.waitForTimeout(500);
  await plugIn(null);
  check((await project()).beat.patterns[0].clap[1] === 'x' && (await boxProject()).beat.patterns[0].clap[1] === 'x', 'a beat made before the first save outlives a box that lost power');
  await plugIn({ ...theirs, brief: undefined });
  check((await project()).beat.tempo !== 77, 'and a box an older app saved to does not replace it');

  // An export on the virtual box is not work.
  await newChromebook();
  await button('No box right now? Use the virtual box').click();
  await page.locator('.shell').waitFor({ timeout: 60_000 });
  await page.waitForTimeout(3500);
  await open('Box');
  await button('Export project file').click();
  await page.waitForTimeout(800);
  check(/^[A-Za-z0-9]{8}$/.test((await project()).brief.team) && await page.evaluate(() => localStorage.getItem('313studio:pretend_work')) !== 'true', 'an export on the virtual box makes an id, and no work to carry');

  // A beat made on the box before the first pick: the pick asks.
  await newChromebook();
  await plugIn(null);
  await open('Beat');
  await button('Play on box').click();
  await key('LIVE', true);
  for (let i = 0; i < 6; i++) await hit(1, 200);
  await key('LIVE', false);
  questions = 0;
  await open('Box');
  await card('Melodic synth').click();                      // at once: the page may not have heard the beat yet
  check(questions === 1, 'a pick asks before it replaces a beat made on the box');
  await save();
  check((await boxProject()).personality === 'melodic_synth' && !(await earned()).includes(3), 'the synth is on the box, and no beat mission is earned');
  await plugIn(null);
  check(await says(NONE), 'a fresh drum box is not the synth');
  await save();
  const synth = await boxProject();
  check(synth.beat.tempo === 100 && !('kick' in synth.beat.patterns[0]) && !('kick' in (await project()).beat.patterns[0]), 'Save to box brings no drums into the synth');
  check(!(await earned()).includes(3), 'and ticks no mission');
  check(problems.length === 0, 'no page errors ' + problems.join(' | '));
} catch (e) {
  console.error('FAILED:', e.message, problems);
  await page.screenshot({ path: process.env.SHOT ?? 'handover-failed.png' });
  process.exitCode = 1;
} finally {
  server.kill();
  box.kill();
  await browser.close();
  rmSync(DIR, { recursive: true, force: true });
}
