// What a knob does now, in a word or two, for the picture of the box. Lessons call the knobs 1, 2 and 3 from the left.
import type { Mapping, Project } from '../project/types';
import { findTarget } from '../project/options';

/** The knobs as project.json names them, from the left. */
export const KNOB_IDS: (keyof Project['knobs'])[] = ['tone', 'decay', 'fx'];

const SETTINGS = new Map([
  ['pitch', 'Pitch'], ['tone_hz', 'Tone'], ['decay_ms', 'Length'], ['attack_ms', 'Attack'], ['volume', 'Loudness'], ['fx', 'Send'],
]);

/** Short names for targets. `selected.*` turns the picked sound, `all.*` every sound at once. */
const SHORT: Record<string, string> = {
  none: 'No job',
  'all.tone_hz': 'All tone',
  'all.decay_ms': 'All length',
  'all.attack_ms': 'All attack',
  'fx.echo.mix': 'Echo',
  'fx.echo.feedback': 'Repeats',
  'fx.drive': 'Drive',
  'fx.crush': 'Lo-fi',
  'beat.tempo': 'Tempo',
  'beat.swing': 'Swing',
  volume: 'Volume',
};

const ROOM = 12;         // letters that fit between two knobs in the picture

/** The job of a mapping, short enough for the picture. */
export function shortTarget(target: string | undefined): string {
  if (!target) return SHORT.none;
  if (Object.hasOwn(SHORT, target)) return SHORT[target];
  const parts = target.split('.');
  const setting = SETTINGS.get(parts[parts.length - 1]);
  if (setting && parts[0] === 'sounds' && parts.length === 3) {
    const both = `${parts[1].replace(/_/g, ' ')} ${setting.toLowerCase()}`;
    return both.length <= ROOM ? both : setting;
  }
  if (setting) return setting;
  return (findTarget(target)?.label ?? parts[parts.length - 1]).slice(0, ROOM);
}

const normalTarget = (index: number, mapping: Mapping | undefined) => index === 2 ? "volume" : mapping?.target;

/** "1 Drive" */
export const knobLabel = (index: number, mapping: Mapping | undefined) => `${index + 1} ${shortTarget(normalTarget(index, mapping))}`;

/** The same for a screen reader, in full: "Knob 1, Drive (crunch)". */
export function knobWords(index: number, mapping: Mapping | undefined): string {
  const target = normalTarget(index, mapping) ?? 'none';
  return `Knob ${index + 1}, ${findTarget(target)?.label ?? shortTarget(target)}`;
}
