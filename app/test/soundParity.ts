// Compares a sound the app resolved with the one the box made (lib/box/project.py normalize_sound), field by field.
// A field the app leaves out counts as the box's default for it. Used by test/soundRecipe.test.ts on the shared
// fixture firmware/tests/fixtures/sound_moves.json.
import type { SoundRecipe } from '../src/project/types';

const DEFAULTS: Record<string, unknown> = {
  attack_ms: 1, tone_hz: 0, resonance: 0.7, fx: 0, drop: null, layer: null, hold: false, release_ms: 150, filter: 'low',
  note: null, choke: null,
};
const LAYER_DEFAULTS: Record<string, unknown> = { wave: 'sine', pitch: 220, decay_ms: 200, volume: 0.5, semis: null };
const FIELDS = ['wave', 'pitch', 'note', 'attack_ms', 'decay_ms', 'tone_hz', 'resonance', 'volume', 'fx', 'hold', 'release_ms', 'filter', 'drop', 'layer'];

const close = (a: unknown, b: unknown) =>
  typeof a === 'number' && typeof b === 'number' ? Math.abs(a - b) <= 1e-6 * Math.max(1, Math.abs(b)) : a === b;

/** The fields where the app and the box differ, as "field: app vs box". Empty when they agree. */
export function differences(app: SoundRecipe, box: Record<string, unknown>): string[] {
  const out: string[] = [];
  const a = app as unknown as Record<string, unknown>;
  for (const key of FIELDS) {
    if (!(key in box)) continue;
    const want = box[key];
    const got = a[key] === undefined ? DEFAULTS[key] : a[key];
    if (key === 'drop' || key === 'layer') {
      if (want === null || got === null || got === undefined) {
        if ((want ?? null) !== (got ?? null)) out.push(`${key}: ${JSON.stringify(got)} vs ${JSON.stringify(want)}`);
        continue;
      }
      const g = got as Record<string, unknown>;
      for (const [k, v] of Object.entries(want as Record<string, unknown>)) {
        const mine = g[k] === undefined ? (key === 'layer' ? LAYER_DEFAULTS[k] : undefined) : g[k];
        if (!close(mine ?? null, v ?? null)) out.push(`${key}.${k}: ${JSON.stringify(mine)} vs ${JSON.stringify(v)}`);
      }
      continue;
    }
    if (!close(got ?? null, want ?? null)) out.push(`${key}: ${JSON.stringify(got)} vs ${JSON.stringify(want)}`);
  }
  return out;
}
