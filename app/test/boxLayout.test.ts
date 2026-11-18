import { describe, expect, it } from 'vitest';
import { BOARD, dragKnob, FACE_KEYS, KNOBS, OLED_MODULE, PADS, padGridOrder, SHOULDER_KEYS, stepKnob } from '../src/ui/boxLayout';
import { KEYS } from '../src/ui/Keys';

describe('box layout', () => {
  it('has 16 pads numbered from the bottom left: left to right, then up a row', () => {
    expect(PADS).toHaveLength(16);
    expect(PADS[0]).toEqual({ x: 50, y: 79 });             // pad 1 is the bottom-left pad
    expect(PADS[3].x).toBeGreaterThan(PADS[0].x);
    expect(PADS[3].y).toBe(PADS[0].y);
    expect(PADS[4].x).toBe(PADS[0].x);
    expect(PADS[4].y).toBeLessThan(PADS[0].y);              // the next row is higher up
    expect(PADS[15]).toEqual({ x: 80, y: 55 });            // pad 16 is the top-right pad
  });

  it('draws a pad grid with the top row (pads 13 to 16) first', () => {
    const order = padGridOrder();
    expect(order).toHaveLength(16);
    expect(order.slice(0, 4)).toEqual([12, 13, 14, 15]);
    expect(order.slice(12)).toEqual([0, 1, 2, 3]);
    expect([...order].sort((a, b) => a - b)).toEqual(Array.from({ length: 16 }, (_, n) => n));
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
