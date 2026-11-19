import { readFileSync } from 'node:fs';
import { describe, expect, it } from 'vitest';
import { frameToPath, OLED_HEIGHT, OLED_WIDTH, renderFrame } from '../src/ui/oledRender';
import { asView, idleScreen, type View } from '../src/ui/oledView';
import { starter } from '../src/project/starter';
import { upgradeProject } from '../src/project/upgrade';

// Made by firmware/tools/dump_oled_frames.py: each View, and the pixels softscreen.py draws for it.
interface Fixture { name: string; view: View; fade: number; rows: string[] }
const fixtures: Fixture[] = JSON.parse(new TextDecoder().decode(readFileSync(new URL('./fixtures/oled-frames.json', import.meta.url))));

const asRows = (fb: Uint8Array[]) => fb.map((row) => Array.from(row, (p) => (p ? '1' : '0')).join(''));
const litCount = (fb: Uint8Array[]) => fb.reduce((n, row) => n + row.reduce((m, p) => m + p, 0), 0);

describe('OLED renderFrame matches the box reference picture', () => {
  it('has fixtures to check', () => {
    expect(fixtures.length).toBeGreaterThanOrEqual(12);
  });

  for (const f of fixtures) {
    it(`draws "${f.name}" pixel for pixel`, () => {
      const rows = asRows(renderFrame(f.view, f.fade));
      expect(rows).toHaveLength(OLED_HEIGHT);
      rows.forEach((row, y) => expect(row, `row ${y}`).toBe(f.rows[y]));
    });
  }
});

describe('OLED picture', () => {
  it('draws the home grid for the idle screen of a fresh project', () => {
    const p = starter();
    const view = idleScreen(p);
    expect(asView(view)).not.toBeNull();
    expect(view.label).toEqual(['', 'plain']);
    expect(view.take).toBeNull();
    p.pads.forEach((name, n) => expect(view.grid[n]).toBe(!name ? 'B' : n === 0 ? 'M' : 'D'));
    expect(litCount(renderFrame(view))).toBeGreaterThan(16);
  });

  it('accepts a view from the box and refuses anything else', () => {
    for (const f of fixtures) expect(asView(f.view)).toEqual(f.view);
    expect(asView(undefined)).toBeNull();
    expect(asView(null)).toBeNull();
    expect(asView({ ...fixtures[0].view, grid: 'short' })).toBeNull();
    expect(asView({ ...fixtures[0].view, grid: 'Q'.repeat(16) })).toBeNull();
    expect(asView({ ...fixtures[0].view, take: { value: 'X' } })).toBeNull();
  });

  it('refuses the first design\'s view, so an older box falls back to the idle screen', () => {
    const old = { chip: ['HOME', 'plain'], status: 'P1  120BPM', shift: false, hook: false, transport: 'stop', big: 'KICK',
      bigStyle: 'plain', bar: 0, glitch: false, lines: ['', '', '', ''], map: 'O'.repeat(16), strip: Array(16).fill(0), sheet: false };
    expect(asView(old)).toBeNull();
  });

  it('turns a frame into merged runs, one rectangle per run of lit pixels', () => {
    const fb = Array.from({ length: OLED_HEIGHT }, () => new Uint8Array(OLED_WIDTH));
    fb[0].set([1, 1, 1], 0);
    fb[2][127] = 1;
    expect(frameToPath(fb)).toBe('M0 0h3v1h-3zM127 2h1v1h-1z');
  });
});

describe('old project files', () => {
  it('reads a saved "shift" moves setting as "live", like the box does', () => {
    const old = starter();
    (old.moves as { when: string }).when = 'shift';
    expect(upgradeProject(old).moves.when).toBe('live');
    expect(upgradeProject({ ...old, moves: { ...old.moves, when: 'always' } }).moves.when).toBe('always');
  });
});
