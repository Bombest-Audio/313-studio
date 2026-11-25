// Print: play a dry sound through the project's drive, lo-fi and echo, and keep what comes out as a new recording.
// The box plays recordings dry, so this is how a recording gets the team's effects. Same sums as the box (effects.ts).
import type { Project } from '../project/types';
import { dirtSettings, dirtWord, echoGains, EchoLine } from './effects';
import { BOX_RATE, encodeWav } from './wav';

export const PRINT_SECONDS = 3;
const MOST = BOX_RATE * PRINT_SECONDS;
const QUIET = 0.004;                   // about -48 dB: the echo's tail ends here
const FADE = Math.round(BOX_RATE * 0.02);

type Fx = Project['fx'];

/** True when the effects would leave a sound as it is. */
export function effectsAreOff(fx: Fx): boolean {
  const { drive, lofi } = dirtSettings(fx);
  return drive === 0 && lofi === 0 && echoGains(fx.echo.mix).wet === 0;
}

/** "Drive 40%, lo-fi 0%, echo 30%" */
export function effectWords(fx: Fx): string {
  const percent = (v: number) => `${Math.round(v * 100)}%`;
  return `Drive ${percent(fx.drive)}, lo-fi ${percent(fx.crush)}, echo ${percent(fx.echo.mix)}`;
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
