// Two things a team with few boxes will do, in real Chrome: get stuck in a loop on the virtual box, and carry work from
// the virtual box to a real one. The "real" box is firmware/sim/serve.py behind a pretend USB port, so the app takes the
// same path as with a real box.   npm run build && node e2e/handover.mjs
import { spawn } from 'node:child_process';
import { chromium } from 'playwright-core';

const PORT = Number(process.env.STUDIO_TEST_PORT ?? 8796);
const BOX = Number(process.env.BOX_TEST_PORT ?? 8317);
const start = (cmd, args, ready, env = {}) => new Promise((resolve, reject) => {
  const child = spawn(cmd, args, { stdio: ['ignore', 'pipe', 'inherit'], env: { ...process.env, PYTHONUNBUFFERED: '1', ...env } });
  child.stdout.on('data', (d) => String(d).includes(ready) && resolve(child));
  child.on('exit', (code) => reject(new Error(`${cmd} stopped (${code})`)));
});
const server = await start(process.execPath, ['node_modules/vite/bin/vite.js', 'preview', '--port', String(PORT), '--strictPort', '--host', 'localhost'], String(PORT));
const box = await start('python3', ['../firmware/sim/serve.py'], String(BOX), { PORT: String(BOX) });

const browser = await chromium.launch({ channel: 'chrome', args: ['--disable-crashpad-for-testing'] });
const page = await (await browser.newContext({ viewport: { width: 1366, height: 768 } })).newPage();
const problems = [];
page.on('pageerror', (e) => problems.push(e.message));
page.on('dialog', (d) => d.accept());
await page.addInitScript((port) => {
  Object.defineProperty(navigator, 'serial', { configurable: true, value: {
    getPorts: async () => [],
    requestPort: async () => {
      let ws;
      return {
        async open() {
          ws = new WebSocket(`ws://localhost:${port}`);
          await new Promise((ok, no) => { ws.onopen = ok; ws.onerror = () => no(new Error('no box')); });
          window.__box = ws;
          this.readable = new ReadableStream({ start(c) { ws.onmessage = (e) => c.enqueue(new TextEncoder().encode(e.data)); ws.onclose = () => { try { c.close(); } catch { /* cancelled */ } }; } });
          const dec = new TextDecoder();
          this.writable = new WritableStream({ write(b) { ws.send(dec.decode(b)); } });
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
  check(problems.length === 0, 'no page errors ' + problems.join(' | '));
} catch (e) {
  console.error('FAILED:', e.message, problems);
  await page.screenshot({ path: process.env.SHOT ?? 'handover-failed.png' });
  process.exitCode = 1;
} finally {
  server.kill();
  box.kill();
  await browser.close();
}
