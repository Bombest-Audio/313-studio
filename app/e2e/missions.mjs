// Does what a team does, in real Chrome with no box: all seven missions on the virtual box, with the Wi-Fi off.
//   npm run build && npm run e2e
// The clicks here are the clicks in the instructors' answer key. If a button is renamed, this fails.
// Options: --shots <folder> saves a picture after each mission. --slow 6 slows the page down like a small Chromebook.
import { spawn } from 'node:child_process';
import { mkdirSync } from 'node:fs';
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
page.on('dialog', (d) => d.accept());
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
  const saveButton = page.getByRole('banner').getByRole('button', { name: 'Save to box', exact: true });
  await saveButton.click();
  await page.waitForFunction(() => {
    const button = document.querySelector('header.top button.primary');
    return button?.textContent === 'Save to box' && !button.disabled;
  }, null, { timeout: 30_000 });
  await page.waitForTimeout(3500);          // the box restarts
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

  await open('Sounds');
  await button('New sound from this one').click();
  await page.getByRole('heading', { name: 'my sound' }).waitFor();
  await open('Controls');
  await button('Pads').click();
  await button('Pad 12: crash').click();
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
  const fx = page.locator('.card').filter({ has: page.getByRole('heading', { name: 'FX knob', exact: true }) });
  await fx.getByLabel('Changes').selectOption('Pitch of the selected sound');
  await open('Play');
  const knob = page.locator('[aria-label="FX knob"]');
  await knob.focus();
  for (const way of ['ArrowDown', 'ArrowUp']) {          // all the way down, then all the way up: a knob must reach its setting first
    for (let i = 0; i < 20; i++) {
      await knob.press(way);
      await page.waitForTimeout(60);
    }
  }
  await ticked(4);

  await open('Code');
  await page.getByLabel('What do you want?').fill('When I press pad 16, show READY on the screen. Keep what the pad already does.');
  await button("Copy prompt for your team's AI chat").click();
  const answer = 'import box\n\n@box.on_pad\ndef pad_hit(n):\n    if n == 0:\n        box.screen.text("HELLO")\n    if n == 15:\n        box.screen.text("READY")\n        box.beat.next_pattern()\n';
  await page.getByLabel(/^Paste the/).fill('```python\n' + answer + '```');
  await button('Show the changes').click();
  await button('Accept changes').click();
  await button('Run on box').click();
  await ticked(5);

  const editor = page.locator('.cm-content');
  await editor.click();
  await page.keyboard.press('ControlOrMeta+a');
  await page.keyboard.insertText(answer.replace('def pad_hit(n):', 'def pad_hit(n)'));
  await button('Run on box').click();
  await page.getByText(/missing colon/i).first().waitFor({ timeout: 15_000 });
  await button('Back to last working').click();
  await page.waitForFunction(() => document.querySelector('.cm-content')?.textContent.includes('def pad_hit(n):'),
    null, { timeout: 15_000 });
  await save();

  await open('Box');
  await page.getByLabel("Who it's for").first().fill('kids on my block');
  await page.getByLabel('One person in it').fill('my cousin, 7, loves loud sounds');
  await page.getByLabel('What they need').fill('a loud toy that is easy');
  await page.getByRole('radio', { name: /Beat machine/ }).click();
  await ticked(6);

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
  console.log('all seven, no box, no Wi-Fi');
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
