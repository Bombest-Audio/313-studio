// What a team with few boxes will do, in real Chrome: get stuck in a loop on the virtual box, carry work from the virtual
// box to a real one, and plug in a box that holds another team's work. The "real" boxes are firmware/sim/serve.py (and
// otherTeamBox.py) behind a pretend USB port, so the app takes the same path as with a real box.   npm run build && node e2e/handover.mjs
import { spawn } from 'node:child_process';
import { chromium } from 'playwright-core';

const PORT = Number(process.env.STUDIO_TEST_PORT ?? 8796);
const BOX = Number(process.env.BOX_TEST_PORT ?? 8317);
const OTHER_BOX = Number(process.env.OTHER_BOX_TEST_PORT ?? 8318);
const start = (cmd, args, ready, env = {}) => new Promise((resolve, reject) => {
  const child = spawn(cmd, args, { stdio: ['ignore', 'pipe', 'inherit'], env: { ...process.env, PYTHONUNBUFFERED: '1', ...env } });
  child.stdout.on('data', (d) => String(d).includes(ready) && resolve(child));
  child.on('exit', (code) => reject(new Error(`${cmd} stopped (${code})`)));
});
const server = await start(process.execPath, ['node_modules/vite/bin/vite.js', 'preview', '--port', String(PORT), '--strictPort', '--host', 'localhost'], String(PORT));
const box = await start('python3', ['../firmware/sim/serve.py'], String(BOX), { PORT: String(BOX) });
const otherBox = await start('python3', ['e2e/otherTeamBox.py'], String(OTHER_BOX), { PORT: String(OTHER_BOX) });

const browser = await chromium.launch({ channel: 'chrome', args: ['--disable-crashpad-for-testing'] });
const page = await (await browser.newContext({ viewport: { width: 1366, height: 768 } })).newPage();
const problems = [];
page.on('pageerror', (e) => problems.push(e.message));
page.on('dialog', (d) => d.accept());
// localStorage 'test:port' picks which pretend box is plugged in. 'test:mute' makes the box never answer a dump.
await page.addInitScript((port) => {
  Object.defineProperty(navigator, 'serial', { configurable: true, value: {
    getPorts: async () => [],
    requestPort: async () => {
      let ws;
      return {
        async open() {
          ws = new WebSocket(`ws://localhost:${localStorage.getItem('test:port') ?? port}`);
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
/** Unplug, and plug in the box on this port. */
const plugIn = async (port, mute = false) => {
  await page.evaluate(([p, m]) => { localStorage.setItem('test:port', p); localStorage.setItem('test:mute', m); }, [String(port), mute ? 'yes' : 'no']);
  await page.reload();
  await button('Connect my box').click();
  await page.locator('.shell').waitFor();
  await page.waitForTimeout(3500);
};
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
  await page.locator('.slider input[type=range]').first().fill('99');
  await open('Controls');
  await page.locator('.soundlist').getByRole('button', { name: 'my sound', exact: true }).click();
  await open('Beat');
  await page.locator('button[aria-label="my_sound, step 2"]').click();        // a row of a sound the box does not have yet
  await page.locator('button[aria-label="snare, step 2"]').click();
  await save();
  let p = await project();
  check(p.pads[0] === 'my_sound' && p.sounds.my_sound.pitch === 99, 'a new sound keeps its changes and its pad on the virtual box');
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
  await page.locator('.slider input[type=range]').first().fill('77');
  await open('Controls');
  await page.locator('.pads button').nth(5).click();
  await page.locator('.soundlist').getByRole('button', { name: 'my sound 2', exact: true }).click();
  await page.waitForTimeout(1000);
  await save();
  p = await project();
  check(p.sounds.my_sound_2?.pitch === 77 && p.pads.includes('my_sound_2'), 'a new sound goes on a pad of a real box');
  await page.locator('li[aria-label="Mission 2: Your sound, done"]').waitFor({ timeout: 5000 });
  check(true, 'mission 2 ticks on a real box');
  const ours = p.brief.team;
  check(/^[A-Za-z0-9]{8}$/.test(ours), 'saving made a team id');
  check((await boxProject()).brief.team === ours, 'and the box carries it');
  check(!(await says(note)), 'our own work is not another team');
  check(await says('This box needs an update. Tell a helper.') === (await page.locator('.pill.ok').innerText()).includes('engine 0.1'),
    'the update warning shows only on an old engine');

  // A second pattern made on the box: the Beat page goes where the box is, but not in the middle of a click.
  const toBox = (message) => page.evaluate((m) => window.__box.send(`@313 ${JSON.stringify(m)}\n`), message);
  await toBox({ set: 'beat.patterns.1.clap', v: 'x...............' });
  await toBox({ set: 'beat.current', v: 1 });
  await open('Beat');
  await button('Play on box').click();
  await page.getByText('Pattern 2 of 2').waitFor({ timeout: 5000 });
  const square = (name) => page.locator(`button[aria-label="${name}"]`);
  check(await square('clap, step 1').getAttribute('aria-pressed') === 'true', 'the Beat page shows the pattern the box is on, with what is in it');
  await square('clap, step 9').click();
  await toBox({ set: 'beat.current', v: 0 });
  await page.waitForTimeout(1500);
  check(await says('Pattern 2 of 2'), 'it stays on the pattern the team is clicking in');
  await page.getByText('Pattern 1 of 2').waitFor({ timeout: 5000 });
  await button('Stop').click();
  check((await boxProject()).beat.patterns[1].clap === 'x.......x.......', 'the click reached that pattern on the box');
  check(true, 'then it follows the box again');

  // A box that holds another team's work.
  await plugIn(OTHER_BOX);
  check(await says(note), 'a box with another team says so');
  check((await boxProject()).brief.team === 'them5678', 'and nothing is written to it yet');
  await open('Beat');
  await page.locator('button[aria-label="snare, step 4"]').click();
  check(!(await page.evaluate(() => window.__sent.some((text) => text.includes('"set"')))), 'changes here are not sent to their box');
  await save();
  const onBox = await boxProject();
  check(onBox.brief.team === ours && onBox.sounds.my_sound.pitch === 99 && !onBox.sounds.theirs, 'Save to box puts our project on it');
  check(onBox.beat.tempo === 120 && onBox.beat.patterns[0].snare[3] === 'x' && (await project()).beat.tempo === 120, 'with our beat, not theirs');
  check(!(await says(note)), 'and the note goes away');
  check(await page.locator('li[aria-label="Mission 2: Your sound, done"]').isVisible(), 'earned missions stay');

  // The same, when the box never answers the question it is asked on connect: the save asks again, and warns first.
  await plugIn(OTHER_BOX, true);
  check(!(await says(note)), 'a box that does not answer is not called another team');
  await save();
  await page.getByText('The box did not send its beat. Press Save to box again.').waitFor({ timeout: 5000 });
  check(true, 'with no answer Save to box says so, as before');
  await page.evaluate(() => localStorage.setItem('test:mute', 'no'));
  await save();
  check(await says(note) && (await boxProject()).brief.team === 'them5678', 'when it answers at last, the first press warns and writes nothing');
  await save();
  check((await boxProject()).brief.team === ours && !(await says(note)), 'the second press puts ours on it');

  // Back on a box with nobody's work, nothing is left over.
  await plugIn(BOX);
  check(!(await says(note)), 'the note does not follow us to another box');
  await page.reload();
  await button('No box right now? Use the virtual box').click();
  await page.locator('.shell').waitFor({ timeout: 60_000 });
  await page.waitForTimeout(3500);
  check(!(await says(note)), 'the virtual box is never another team');
  check(problems.length === 0, 'no page errors ' + problems.join(' | '));
} catch (e) {
  console.error('FAILED:', e.message, problems);
  await page.screenshot({ path: process.env.SHOT ?? 'handover-failed.png' });
  process.exitCode = 1;
} finally {
  server.kill();
  box.kill();
  otherBox.kill();
  await browser.close();
}
