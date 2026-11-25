// The choices shown in the Knobs, Moves and Hand panels. The names match lib/box/mapping.py and docs/project-format.md.
import type { Action, Mapping } from './types';

export interface TargetOption {
  value: string;
  label: string;
  min: number;
  max: number;
}

export const TARGETS: TargetOption[] = [
  { value: 'none', label: 'Nothing', min: 0, max: 1 },
  { value: 'selected.pitch', label: 'Pitch of the selected sound', min: 55, max: 880 },
  { value: 'selected.tone_hz', label: 'Brightness of the selected sound', min: 400, max: 9000 },
  { value: 'selected.decay_ms', label: 'Length of the selected sound', min: 20, max: 1500 },
  { value: 'selected.volume', label: 'Loudness of the selected sound', min: 0, max: 1 },
  { value: 'selected.fx', label: 'Effect send of the selected sound', min: 0, max: 1 },
  { value: 'all.tone_hz', label: 'Brightness of every sound', min: 400, max: 9000 },
  { value: 'all.decay_ms', label: 'Length of every sound', min: 80, max: 1200 },
  { value: 'all.attack_ms', label: 'Fade-in of every sound', min: 0, max: 200 },
  { value: 'fx.echo.mix', label: 'Echo amount', min: 0, max: 1 },
  { value: 'fx.echo.feedback', label: 'Echo repeats', min: 0, max: 0.9 },
  { value: 'fx.drive', label: 'Drive (crunch)', min: 0, max: 1 },
  { value: 'fx.crush', label: 'Lo-fi', min: 0, max: 0.6 },
  { value: 'beat.tempo', label: 'Tempo', min: 60, max: 180 },
  { value: 'beat.swing', label: 'Swing', min: 0, max: 0.6 },
  { value: 'volume', label: 'Whole box volume', min: 0, max: 1 },
];

export const ACTIONS: { value: Action; label: string }[] = [
  { value: 'none', label: 'Nothing' },
  { value: 'tempo_up', label: 'Faster' },
  { value: 'tempo_down', label: 'Slower' },
  { value: 'next_pattern', label: 'Next pattern' },
  { value: 'prev_pattern', label: 'Previous pattern' },
  { value: 'randomize', label: 'Shuffle the beat' },
  { value: 'clear', label: 'Clear the beat' },
  { value: 'toggle_play', label: 'Play / stop' },
];

export function findTarget(value: string): TargetOption | undefined {
  return TARGETS.find((t) => t.value === value);
}

/** Pick a new target and move min/max to sensible values for it.
 *  Tilt on a pitch target means semitones around where the pitch started, so its range is -12 to +12. */
export function mappingFor(target: string, tilt = false): Mapping {
  const option = findTarget(target) ?? TARGETS[0];
  if (tilt && target.endsWith('.pitch')) return { target, min: -12, max: 12 };
  return { target: option.value, min: option.min, max: option.max };
}

export function isMapped(m: Mapping): boolean {
  return m.target !== 'none';
}

const ACTION_CODE: Record<Action, string> = {
  none: 'pass',
  tempo_up: 'box.beat.tempo += 5',
  tempo_down: 'box.beat.tempo -= 5',
  next_pattern: 'box.beat.next_pattern()',
  prev_pattern: 'box.beat.prev_pattern()',
  randomize: 'pass   # the box shuffles the beat for you; there is no box.* call for it',
  clear: 'box.beat.clear()',
  toggle_play: 'box.beat.toggle_play()',
};

/** The line of my_box.py that does the same as a simple-mode action. Shown in "Show the code". */
export function actionCode(action: Action): string {
  return ACTION_CODE[action];
}
