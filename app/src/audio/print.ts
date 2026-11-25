// Print: play a dry sound through the project's drive, lo-fi and echo, and keep what comes out as a new recording.
// The box plays recordings dry, so this is how a recording gets the team's effects. Same sums as the box (effects.ts).
import type { Project } from '../project/types';
import { between, dirtSettings, dirtWord, EchoLine } from './effects';
import { BOX_RATE, encodeWav } from './wav';

export const PRINT_SECONDS = 3;
const MOST = BOX_RATE * PRINT_SECONDS;
const QUIET = 0.004;                   // about -48 dB: the echo's tail ends here
const FADE = Math.round(BOX_RATE * 0.02);

type Fx = Project['fx'];

// An echo turned off in code keeps a mix of 0.006, so the box's echo buffer empties (ECHO_QUIET in mapping.py). It is
// about 38 dB down: off, to an ear.
const ECHO_OFF = 0.006;

/** True when the effects would leave a sound as it is, or so near that nobody could hear it. */
export function effectsAreOff(fx: Fx): boolean {
  const { drive, lofi } = dirtSettings(fx);
  return drive === 0 && lofi === 0 && fx.echo.mix <= ECHO_OFF;
}

/** The effects in the project a box sent (its knobs and code change them there), or null when it sent none we can use. */
export function fxFromBox(boxProject: unknown): Fx | null {
  const fx = (boxProject as { fx?: Record<string, unknown> } | null | undefined)?.fx;
  const echo = fx?.echo as Record<string, unknown> | null | undefined;
  const numbers = [fx?.drive, fx?.crush, echo?.mix, echo?.time_ms, echo?.feedback];
  if (!numbers.every((n): n is number => typeof n === 'number' && Number.isFinite(n))) return null;
  const [drive, crush, mix, time_ms, feedback] = numbers;
  return {
    drive: between(drive, 0, 1), crush: between(crush, 0, 1),
    echo: { mix: between(mix, 0, 1), time_ms: between(time_ms, 20, 500), feedback: between(feedback, 0, 0.95) },
  };
}

/** "Drive 40%, lo-fi 0%, echo 30%" */
export function effectWords(fx: Fx): string {
  const percent = (v: number) => `${Math.round(v * 100)}%`;
  return `Drive ${percent(fx.drive)}, lo-fi ${percent(fx.crush)}, echo ${percent(fx.echo.mix <= ECHO_OFF ? 0 : fx.echo.mix)}`;
}

/** A dry sound (at the box's rate) through drive, lo-fi and echo. The echo may ring on, to 3 seconds in all. */
export function printThrough(dry: Float32Array, fx: Fx): Float32Array {
  const stages = dirtSettings(fx);
  const echo = new EchoLine({ mix: fx.echo.mix, seconds: fx.echo.time_ms / 1000, feedback: fx.echo.feedback });
  const out = new Float32Array(MOST);
  for (let i = 0; i < MOST; i++) {
    const word = i < dry.length ? Math.trunc(Math.max(-1, Math.min(1, dry[i])) * 32767) : 0;
    out[i] = echo.next(dirtWord(word, stages)) / 32768;
  }
  let end = MOST;
  while (end > Math.min(dry.length, MOST) && Math.abs(out[end - 1]) < QUIET) end--;
  const kept = out.slice(0, end);
  const fade = Math.min(FADE, end);
  for (let i = 0; i < fade; i++) kept[end - 1 - i] *= i / fade;      // a tail cut at 3 seconds ends without a click
  return kept;
}

/** Both as WAV files for the box. */
export function printPair(dry: Float32Array, fx: Fx): { dry: Uint8Array; wet: Uint8Array } {
  return { dry: encodeWav(dry.slice(0, MOST)), wet: encodeWav(printThrough(dry, fx)) };
}
