import { describe, expect, it } from 'vitest';
import { BOARD, dragKnob, FACE_KEYS, KNOBS, OLED_MODULE, PADS, SHOULDER_KEYS, stepKnob } from '../src/ui/boxLayout';
import { KEYS } from '../src/ui/Keys';
import { logoPath, stepCells } from '../src/ui/Oled';

describe('box layout', () => {
  it('has 16 pads numbered row by row from the top left, like pins.py', () => {
    expect(PADS).toHaveLength(16);
    expect(PADS[0]).toEqual({ x: 50, y: 55 });
    expect(PADS[3].x).toBeGreaterThan(PADS[0].x);
    expect(PADS[3].y).toBe(PADS[0].y);
    expect(PADS[4].x).toBe(PADS[0].x);
    expect(PADS[4].y).toBeGreaterThan(PADS[0].y);
  });

  it('names every key the Keys panel documents', () => {
    const drawn = [...FACE_KEYS, ...SHOULDER_KEYS].map((k) => k.name).sort();
    expect(drawn).toEqual(KEYS.map(([name]) => name).sort());
  });

  it('lists the knobs in the order the box reports them', () => {
    expect(KNOBS.map((k) => k.name)).toEqual(['TONE', 'DECAY', 'FX']);
  });

  it('keeps every part on the board', () => {
    const spots = [...PADS, ...FACE_KEYS, ...SHOULDER_KEYS, ...KNOBS];
    for (const s of spots) {
      expect(s.x).toBeGreaterThan(0);
      expect(s.x).toBeLessThan(BOARD.width);
      expect(s.y).toBeGreaterThanOrEqual(0);
      expect(s.y).toBeLessThan(BOARD.height);
    }
    expect(OLED_MODULE.x + OLED_MODULE.width).toBeLessThan(BOARD.width);
  });
});

describe('knob turning', () => {
  it('turns up when dragged up and down when dragged down', () => {
    expect(dragKnob(0.5, -80)).toBe(1);
    expect(dragKnob(0.5, 80)).toBe(0);
    expect(dragKnob(0.5, -16)).toBeCloseTo(0.6);
  });

  it('never leaves 0 to 1', () => {
    expect(dragKnob(0.9, -500)).toBe(1);
    expect(dragKnob(0.1, 500)).toBe(0);
    expect(stepKnob(1, 1)).toBe(1);
    expect(stepKnob(0, -1)).toBe(0);
  });

  it('moves a little with each arrow key', () => {
    expect(stepKnob(0.5, 1)).toBe(0.55);
    expect(stepKnob(0.5, -1)).toBe(0.45);
  });
});

describe('OLED picture', () => {
  it('draws 16 step places, tall when lit and a thin line when not', () => {
    const cells = stepCells([true, ...Array(15).fill(false)]);
    expect(cells).toHaveLength(16);
    expect(cells[0].height).toBeGreaterThan(cells[1].height);
    expect(cells[1].height).toBe(1);
    expect(cells[15].x + cells[15].width).toBeLessThanOrEqual(128);
  });

  it('turns logo rows into pixels, left pixel in the top bit', () => {
    const rows = Array(32).fill(0);
    rows[0] = 0x80000001;
    expect(logoPath(rows)).toBe('M0 0h1v1h-1zM31 0h1v1h-1z');
  });
});
