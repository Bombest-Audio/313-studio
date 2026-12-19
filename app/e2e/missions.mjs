// Does what a team does, in real Chrome with no box: all seven missions on the virtual box, with the Wi-Fi off.
//   npm run build && npm run e2e                  the drum machine (D)
//   npm run e2e -- --box S                        the melodic synth, or E for the effects processor
// The clicks are the same on all three: only the card picked differs. They are the clicks in the instructors' answer key,
// found by the exact words on the page, and buttons and pads get a real mouse click. If a word changes, or something covers a
// pad, this fails.
// After a save it asks the virtual box itself what it holds and listens to what it plays, so a save that writes nothing fails too.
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
const URL_ = process.env.STUDIO_URL ?? `http://127.0.0.1:${PORT}/`;      // STUDIO_URL: the same build behind cloudflare/worker.js
const shots = arg('--shots');
const slow = Number(arg('--slow') ?? 1);
const BOXES = {
  D: { card: 'Drum machine', code: 'CIRCUITPY/my_box.py', project: 'CIRCUITPY/project.json', id: 'beat_machine', pad1: 'kick' },
  S: { card: 'Melodic synth', code: 'examples/melodic_synth.py', project: 'examples/melodic_synth_project.json', id: 'melodic_synth', pad1: 'n1' },
  E: { card: 'Effects processor', code: 'examples/effects_box.py', project: 'examples/effects_box_project.json', id: 'effects_box', pad1: 'pluck', pad14: 'CRUNCH' },
};
const box = BOXES[arg('--box') ?? 'D'];
if (!box) throw new Error('--box is D, S or E');
const firmware = (name) => readFileSync(new URL(`../../firmware/${name}`, import.meta.url), 'utf8');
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
// The virtual box talks to the page over a MessageChannel: keep what it says, and a way to ask it things.
await page.addInitScript(() => {
  const Plain = window.MessageChannel;
  window.__says = '';
  window.MessageChannel = function () {
    const channel = new Plain();
    channel.port1.addEventListener('message', (e) => { if (typeof e.data?.data === 'string') window.__says += e.data.data; });
    window.__boxPort = channel.port1;
    return channel;
  };
});
const problems = [];
page.on('pageerror', (e) => problems.push(e.message));
let questions = 0;
page.on('dialog', (d) => { questions++; return d.accept(); });
if (slow > 1) await (await context.newCDPSession(page)).send('Emulation.setCPUThrottlingRate', { rate: slow });

const button = (name) => page.getByRole('button', { name, exact: typeof name === 'string' });
const open = (name) => page.locator('nav.nav').getByRole('button', { name, exact: true }).click();
const pad = async (n) => {
  await page.locator(`.boxmodel [aria-label^="Pad ${n}:"]`).click({ delay: 60, timeout: 5000 });
  await page.waitForTimeout(40);
};
/** The messages the virtual box sent since `forget`, oldest first. */
const forget = () => page.evaluate(() => { window.__says = ''; });
const heard = () => page.evaluate(() => [...window.__says.matchAll(/^@313 (\{.*\})\r?$/gm)].map((m) => JSON.parse(m[1])));
/** Press a pad: the sound the box plays for it, and the team text its screen shows. */
const press = async (n) => {
  await forget();
  await pad(n);
  await page.waitForTimeout(500);
  const said = await heard();
  return { sound: said.find((m) => m.heard && !m.heard.beat)?.heard.sound, screen: said.flatMap((m) => (m.screen?.view?.take ? [JSON.stringify(m.screen.view.take)] : [])).join() };
};
/** The project on the virtual box's side of the cable, not the page's copy of it. */
const onBox = async () => {
  await forget();
  await page.evaluate(() => window.__boxPort.postMessage({ write: '@313 {"cmd":"dump"}\n' }));
  await page.waitForFunction(() => /^@313 \{"project".*\}\r?$/m.test(window.__says), null, { timeout: 5000 });
  return (await heard()).find((m) => m.project).project;
};
/** A field by the exact words above it. */
const field = (words) => page.locator('main label').filter({ has: page.locator(`xpath=./span[normalize-space()="${words}"]`) }).locator('input, textarea, select');
const save = async () => {
  await page.getByRole('banner').getByRole('button', { name: 'Save to box', exact: true }).click();
  await page.waitForFunction(() => {
    const button = document.querySelector('header.top button.primary');
    return button?.textContent === 'Save to box' && !button.disabled;
  }, null, { timeout: 30_000 });
  await page.waitForTimeout(3500);          // the box restarts
};
const check = (ok, text) => {
  if (!ok) throw new Error(text);
  console.log('ok: ' + text);
};
const isTicked = (n) => page.locator(`li[aria-label^="Mission ${n}:"][aria-label$="done"]`).isVisible();
const card = (title) => page.getByRole('group', { name: 'Pick your box', exact: true })
  .locator('button').filter({ has: page.locator(`xpath=./b[1][.="${title}"]`) });
const pickCard = async () => {
  await open('Box');
  await card(box.card).click();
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
  // The engine says so when a kit table is missing from the build (scripts/pretendBox.ts): no team should see that.
  check(!(await heard()).some((m) => /blip|mentor/i.test(m.log ?? '')), 'the virtual box loaded the drum kit: no "short blip" message');

  for (let n = 1; n <= 16; n++) await pad(n);
  await ticked(1);

  const title = page.locator('header.top strong');
  check((await title.innerText()) === 'Drum machine', 'the header names the drum machine before anything is picked');
  await open('Box');
  check(await field('Team or product name').inputValue() === 'Drum machine', 'the name field says the same');
  check(await card('Drum machine').getAttribute('aria-pressed') === 'false', 'no card is marked before the pick');
  const more = page.locator('details').filter({ has: page.locator('summary', { hasText: /^More starting points$/ }) });
  check(await more.count() === 1 && !(await more.evaluate((e) => e.open)), 'More starting points is there, and closed');
  await pickCard();
  check(questions === 0, 'the first pick on an untouched project asks nothing');
  check((await title.innerText()) === box.card, `the header says ${box.card}`);
  check(await card(box.card).getAttribute('aria-pressed') === 'true' && /Picked$/.test(await card(box.card).innerText()), 'the card is marked as picked');
  if (box.card !== 'Drum machine') await page.getByText('Press Save to box to put it on your box').waitFor({ timeout: 2000 });
  await save();
  check(!(await page.getByText('Press Save to box to put it on your box').isVisible()), 'nothing is left to save after Save to box');
  check(await isTicked(1) && !(await isTicked(2)), 'saving the pick ticks nothing, and mission 1 stays');
  const wanted = JSON.parse(firmware(box.project));
  let held = await onBox();
  check(held.personality === box.id && JSON.stringify(held.pads) === JSON.stringify(wanted.pads), 'the box holds the picked project');
  check(/^[A-Za-z0-9]{8}$/.test(held.brief?.team ?? ''), 'with a team id');
  await open('Play');
  for (let n = 1; n <= 4; n++) check((await press(n)).sound === wanted.pads[n - 1], `pad ${n} on the box plays ${wanted.pads[n - 1]}`);
  check(wanted.pads[0] === box.pad1, `pad 1 is ${box.pad1}`);
  if (box.pad14) check((await press(14)).screen.includes(box.pad14), `pad 14 on the box shows ${box.pad14}`);

  await open('Sounds');
  await button('New sound from this one').click();
  await page.getByRole('heading', { name: 'my sound' }).waitFor();
  await open('Controls');
  await button('Pads').click();
  await page.locator('main .pads').getByRole('button', { name: /^Pad 12:/ }).click();
  await page.locator('.soundlist').getByRole('button', { name: 'my sound', exact: true }).click();
  await save();
  await ticked(2);
  held = await onBox();
  check(held.pads[11] === 'my_sound' && !!held.sounds.my_sound, 'the box holds my sound on pad 12');
  await open('Play');
  check((await press(12)).sound === 'my_sound', 'and plays it');

  await open('Beat');
  await page.locator('button[aria-label$=", step 2"]').first().click();
  await button('Play on box').click();
  await page.waitForTimeout(2500);
  await button('Stop').click();
  await ticked(3);

  await open('Controls');
  await button('Knobs').click();
  const knob2 = page.getByRole('group', { name: 'Knob 2', exact: true }).locator('label').filter({ has: page.locator('xpath=./span[.="Changes"]') }).locator('select');
  await knob2.selectOption({ label: 'Pitch of the selected sound' }, { timeout: 5000 });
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
  check(!/shake|tilt|swipe/i.test(await field('What do you want?').getAttribute('placeholder')), 'the example on the Code page needs no sensor');
  await field('What do you want?').fill('When I press pad 16, show READY instead of DROP!. Keep the rest.');
  await button("Copy prompt for your team's AI chat").click();
  const starterCode = firmware(box.code);
  check(await page.locator('.cm-content').evaluate((e, line) => e.innerText.includes(line), 'def pad_hit(n):'), 'the code page has the pad 16 hook');
  const answer = starterCode.replace('box.screen.text("DROP!")', 'box.screen.text("READY")');
  check(answer !== starterCode, 'the same hook is there to change');
  await field('Paste the answer here').fill('```python\n' + answer + '```');
  await button('Show the changes').click();
  await button('Accept changes').click();
  await button('Run on box').click();
  await page.waitForTimeout(6000);
  await ticked(5);
  await open('Play');
  check((await press(16)).screen.includes('READY'), 'pad 16 on the box shows READY');

  // An error that comes long after the run, when the pad is hit: that code is not the one to go back to.
  await open('Code');
  await page.locator('.cm-content').click();
  await page.keyboard.press('ControlOrMeta+a');
  await page.keyboard.insertText(answer.replace('box.screen.text("READY")', 'box.screen.txt("READY")'));
  await button('Run on box').click();
  await page.getByText('Your code is on the box.').waitFor({ timeout: 10_000 });
  await page.waitForTimeout(9000);
  await open('Play');
  await pad(16);
  await page.waitForTimeout(800);
  await open('Code');
  const errorCard = page.getByRole('alert').filter({ hasText: 'IN PLAIN ENGLISH' });
  check(await errorCard.evaluate((e) => e.getBoundingClientRect().bottom < innerHeight), 'the error is on the screen without scrolling');
  await button('Back to last working').click();
  await page.waitForFunction(() => document.querySelector('.cm-content')?.textContent.includes('box.screen.text("READY")'), null, { timeout: 5000 });
  await button('Run on box').click();
  await page.waitForTimeout(8000);

  await open('Code');
  await page.locator('.cm-content').click();
  await page.keyboard.press('ControlOrMeta+a');
  await page.keyboard.insertText(answer.replace('def pad_hit(n):', 'def pad_hit(n)'));
  await button('Run on box').click();
  await page.getByText(/missing colon/i).first().waitFor({ timeout: 15_000 });
  await button('Back to last working').click();
  await page.waitForFunction(() => document.querySelector('.cm-content')?.textContent.includes('def pad_hit(n):'), null, { timeout: 15_000 });
  await save();

  await open('Box');
  await field("Who it's for").fill('kids on my block');
  await field('One person in it').fill('my cousin, 7, loves loud sounds');
  await field('What they need').fill('a loud toy that is easy');
  await ticked(6);                           // the card was picked in workshop 1
  await page.waitForTimeout(500);            // the last letters typed reach storage
  const kept = await page.evaluate(() => localStorage.getItem('313studio:project'));
  await pickCard();
  check(questions === 0 && kept === await page.evaluate(() => localStorage.getItem('313studio:project')), 'picking the same box again keeps the work and asks nothing');

  await open('Controls');
  await button('Screen').click();
  await page.getByLabel(/^Boot text \(10 letters\)/).fill('BOOMBOX');
  await button('Column 5, row 5').click();
  await open('Box');
  await page.getByLabel('Demo lock: only the pads and PLAY work, so nothing changes by accident', { exact: true }).check();
  await field('The problem').fill('there is nothing loud to play');
  await field('What it sounds like').fill('a drum line on a bus');
  await save();
  await ticked(7);
  held = await onBox();
  check(held.demo_lock === true && held.screen.boot_text === 'BOOMBOX', 'the box holds the demo lock and the brand name');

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
