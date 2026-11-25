// Does what a team does, in real Chrome with no box: all seven missions on the virtual box, with the Wi-Fi off.
//   npm run build && npm run e2e                  the drum machine (D)
//   npm run e2e -- --box S                        the melodic synth, or E for the effects processor
// The clicks are the same on all three: only the card picked and knob 2's job in mission 4 differ. The clicks here are the clicks in the instructors' answer key. If a button is renamed, this fails.
// Options: --shots <folder> saves a picture after each mission. --slow 6 slows the page down like a small Chromebook.
import { spawn } from 'node:child_process';
import { mkdirSync, readFileSync } from 'node:fs';
import { join } from 'node:path';
import { chromium } from 'playwright-core';

const arg = (name) => {
  const i = process.argv.indexOf(name);
  return i < 0 ? null : process.argv[i + 1];
};
const PORT = Number(process.env.STUDIO_TEST_PORT ?? 8795);
const URL_ = `http://127.0.0.1:${PORT}/`;
const shots = arg('--shots');
const slow = Number(arg('--slow') ?? 1);
const BOXES = {
  D: { card: 'Drum machine', code: 'CIRCUITPY/my_box.py', knob2: 'selected.pitch' },
  S: { card: 'Melodic synth', code: 'examples/melodic_synth.py', knob2: 'selected.pitch' },
  E: { card: 'Effects processor', code: 'examples/effects_box.py', knob2: 'fx.echo.feedback' },
};
const box = BOXES[arg('--box') ?? 'D'];
if (!box) throw new Error('--box is D, S or E');
if (shots) mkdirSync(shots, { recursive: true });

const server = spawn(process.execPath, ['node_modules/vite/bin/vite.js', 'preview', '--port', String(PORT), '--strictPort', '--host', '127.0.0.1'], { stdio: ['ignore', 'pipe', 'inherit'] });
await new Promise((resolve, reject) => {
  server.stdout.on('data', (d) => String(d).includes(String(PORT)) && resolve());
  server.on('exit', () => reject(new Error('the preview server did not start')));
});

const browser = await chromium.launch({ channel: 'chrome', args: ['--disable-crashpad-for-testing'] });
const context = await browser.newContext({ viewport: { width: 1366, height: 768 } });
await context.grantPermissions(['clipboard-read', 'clipboard-write']);
const page = await context.newPage();
const problems = [];
page.on('pageerror', (e) => problems.push(e.message));
let questions = 0;
page.on('dialog', (d) => { questions++; return d.accept(); });
if (slow > 1) await (await context.newCDPSession(page)).send('Emulation.setCPUThrottlingRate', { rate: slow });

const button = (name) => page.getByRole('button', { name, exact: typeof name === 'string' });
const open = (name) => page.locator('nav.nav').getByRole('button', { name, exact: true }).click();
const pad = async (n) => {
  const p = page.locator(`[aria-label^="Pad ${n}:"]`).first();
  await p.dispatchEvent('pointerdown', { pointerId: 1 });
  await page.waitForTimeout(60);
  await p.dispatchEvent('pointerup', { pointerId: 1 });
  await page.waitForTimeout(40);
};
const save = async () => {
  await button('Save to box').click();
  await button('Save to box').waitFor({ timeout: 30_000 });
  await page.waitForTimeout(3500);          // the box restarts
};
const check = (ok, text) => {
  if (!ok) throw new Error(text);
  console.log('ok: ' + text);
};
const isTicked = (n) => page.locator(`li[aria-label^="Mission ${n}:"][aria-label$="done"]`).isVisible();
const pickCard = async () => {
  await open('Box');
  await page.getByRole('radiogroup', { name: 'Pick your box' }).getByRole('radio', { name: box.card }).click();
};
const ticked = async (n) => {
  await page.locator(`li[aria-label^="Mission ${n}:"][aria-label$="done"]`).waitFor({ timeout: 20_000 });
  if (shots) await page.screenshot({ path: join(shots, `mission-${n}.png`) });
  console.log(`mission ${n} ticked`);
};

try {
  await page.goto(URL_);
  await page.waitForFunction(async () => {
    const name = (await caches.keys()).find((k) => k.startsWith('313-pyodide-'));
    return !!name && (await (await caches.open(name)).keys()).length === 5;
  }, null, { timeout: 60_000 });
  await page.waitForFunction(() => navigator.serviceWorker.controller !== null, null, { timeout: 30_000 });
  await context.setOffline(true);
  await page.reload();
  console.log('Wi-Fi is off');

  let t = Date.now();
  await button('No box right now? Use the virtual box').click();
  await page.locator('.shell').waitFor({ timeout: 60_000 });
  console.log(`virtual box ready in ${((Date.now() - t) / 1000).toFixed(1)} s`);
  await page.waitForTimeout(3500);

  for (let n = 1; n <= 16; n++) await pad(n);
  await ticked(1);

  const title = page.locator('header.top strong');
  check((await title.innerText()) === 'Drum machine', 'the header names the drum machine before anything is picked');
  await pickCard();
  check(questions === 0, 'the first pick on an untouched project asks nothing');
  check((await title.innerText()) === box.card, `the header says ${box.card}`);
  check(await page.getByRole('radio', { name: box.card }).getAttribute('aria-checked') === 'true', 'the card is marked as picked');
  check(!(await page.getByRole('radio', { name: /Pocket synth/ }).isVisible()), 'More starting points is closed');
  if (box.card !== 'Drum machine') await page.getByText('Press Save to box to put it on your box').waitFor({ timeout: 2000 });
  await save();
  check(!(await page.getByText('Press Save to box to put it on your box').isVisible()), 'nothing is left to save after Save to box');
  check(await isTicked(1) && !(await isTicked(2)), 'saving the pick ticks nothing, and mission 1 stays');
  await open('Play');
  for (let n = 1; n <= 4; n++) await pad(n);

  await open('Sounds');
  await button('New sound from this one').click();
  await page.getByRole('heading', { name: 'my sound' }).waitFor();
  await open('Controls');
  await button('Pads').click();
  await page.locator('main .pads').getByRole('button', { name: /^Pad 12:/ }).click();
  await page.locator('.soundlist').getByRole('button', { name: 'my sound', exact: true }).click();
  await save();
  await ticked(2);

  await open('Beat');
  await page.locator('button[aria-label$=", step 2"]').first().click();
  await button('Play on box').click();
  await page.waitForTimeout(2500);
  await button('Stop').click();
  await ticked(3);

  await open('Controls');
  await button('Knobs').click();
  await page.getByRole('group', { name: 'Knob 2' }).getByLabel('Changes').selectOption(box.knob2);
  await open('Play');
  const knob = page.locator('.boxmodel [role="slider"]').nth(1);         // knob 2, the middle one, whatever the picture calls it
  await knob.focus();
  for (const way of ['ArrowDown', 'ArrowUp']) {          // all the way down, then all the way up: a knob must reach its setting first
    for (let i = 0; i < 20; i++) {
      await knob.press(way);
      await page.waitForTimeout(60);
    }
  }
  await ticked(4);

  await open('Code');
  await page.getByLabel('What do you want?').fill('Show HELLO when I hit pad 1');
  await button("Copy prompt for your team's AI chat").click();
  const starterCode = readFileSync(new URL(`../../firmware/${box.code}`, import.meta.url), 'utf8');
  check(await page.locator('.cm-content').evaluate((e, line) => e.innerText.includes(line), 'def pad_hit(n):'), 'the code page has the pad 16 hook');
  const answer = starterCode.replace('    if n == 15:\n', '    if n == 0:\n        box.screen.text("HELLO")\n    if n == 15:\n');
  check(answer !== starterCode, 'the same hook is there to add to');
  await page.getByLabel(/^Paste the/).fill('```python\n' + answer + '```');
  await button('Show the changes').click();
  await button('Accept changes').click();
  await button('Run on box').click();
  await page.waitForTimeout(6000);
  await ticked(5);

  await open('Box');
  await page.getByLabel("Who it's for").first().fill('kids on my block');
  await page.getByLabel('One person in it').fill('my cousin, 7, loves loud sounds');
  await page.getByLabel('What they need').fill('a loud toy that is easy');
  await ticked(6);                           // the card was picked in workshop 1
  await page.waitForTimeout(500);            // the last letters typed reach storage
  const kept = await page.evaluate(() => localStorage.getItem('313studio:project'));
  await pickCard();
  check(questions === 0 && kept === await page.evaluate(() => localStorage.getItem('313studio:project')), 'picking the same box again keeps the work and asks nothing');

  await open('Controls');
  await button('Screen').click();
  await page.getByLabel(/boot text/i).fill('BOOMBOX');
  await button('Column 5, row 5').click();
  await open('Box');
  await page.getByLabel(/^Demo lock/).check();
  await page.getByLabel('The problem').fill('there is nothing loud to play');
  await page.getByLabel('What it sounds like').fill('a drum line on a bus');
  await save();
  await ticked(7);

  if (problems.length) throw new Error('page errors: ' + problems.join(' | '));
  const saved = await page.evaluate(() => JSON.parse(localStorage.getItem('313studio:project')));
  check(/^[A-Za-z0-9]{8}$/.test(saved.brief.team), 'the saved project has a team id');
  console.log(`all seven on the ${box.card}, no box, no Wi-Fi`);
} catch (e) {
  if (shots) await page.screenshot({ path: join(shots, 'failed.png') });
  console.error('FAILED:', e.message);
  console.error(await page.locator('.missions').innerText().catch(() => ''));
  if (problems.length) console.error(problems);
  process.exitCode = 1;
} finally {
  server.kill();
  await browser.close();
}
