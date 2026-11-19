// The prompt pack as a pure function, shared by the browser ("Copy prompt") and the AI helper server (api/_ask.ts).
// The server builds the pack itself from these fields, so a team code only buys help with the box, never a free
// prompt. No Vite or DOM imports here: the cheat sheet comes in as an argument.
import type { Project } from '../project/types';

export type AskKind = 'code' | 'explain' | 'sound' | 'fix';

/** The few project facts the helper sees. Not the whole project.json: no team name, boot text or logo. */
export interface ProjectFacts {
  personality: string;
  sounds: string[];
  pads: (string | null)[];   // 16 entries, 0 = bottom left
  tempo: number;
  patterns: number;
  knobs: { tone: string; decay: string; fx: string };
  tilt: string;
  shake: string;
  swipes: { up: string; down: string; left: string; right: string };
}

export interface AskInput {
  kind: AskKind;
  request: string;            // what the team wants ("" for fix and explain)
  code: string;               // current my_box.py
  facts: ProjectFacts;
  selection?: string;         // for "explain"
  error?: { message: string; traceback: string; line: number | null };  // for "fix"
}

// Per-field caps. The server rejects anything longer, so no field can carry a long prompt of its own.
export const LIMITS = {
  request: 1_000,
  code: 30_000,
  selection: 6_000,
  errorMessage: 1_000,
  traceback: 6_000,
  name: 60,                   // a sound name, a mapping target, a gesture action
  sounds: 64,
};

export function projectFacts(p: Project): ProjectFacts {
  return {
    personality: p.personality,
    sounds: Object.keys(p.sounds),
    pads: p.pads.slice(0, 16),
    tempo: p.beat.tempo,
    patterns: p.beat.patterns.length,
    knobs: { tone: p.knobs.tone.target, decay: p.knobs.decay.target, fx: p.knobs.fx.target },
    tilt: p.moves.tilt_x.target,
    shake: p.moves.shake,
    swipes: { up: p.hand.swipe_up, down: p.hand.swipe_down, left: p.hand.swipe_left, right: p.hand.swipe_right },
  };
}

function summary(f: ProjectFacts): string {
  const pads = f.pads.map((s, i) => `${i}:${s ?? '-'}`).join(' ');
  return [
    `Starting point: ${f.personality}`,
    `Sounds: ${f.sounds.join(', ')}`,
    `Pads (0-15, 0 = bottom left): ${pads}`,
    `Tempo ${f.tempo} BPM, ${f.patterns} pattern(s)`,
    `Knobs: TONE -> ${f.knobs.tone}, DECAY -> ${f.knobs.decay}, FX -> ${f.knobs.fx}`,
    `Tilt left/right -> ${f.tilt}; shake -> ${f.shake}; swipes -> up ${f.swipes.up}, down ${f.swipes.down}, left ${f.swipes.left}, right ${f.swipes.right}`,
  ].join('\n');
}

export function buildPackText(input: AskInput, cheatSheet: string): string {
  const parts: string[] = [];
  parts.push('You are helping a high school team at D-Hack program their 313 Box, a handheld beat machine that runs CircuitPython.');
  parts.push('The box already runs an engine that plays pads, the beat and the knobs. The team adds behaviour in one file, my_box.py, using only the `box` API below.');
  if (input.kind === 'code' || input.kind === 'fix') {
    parts.push(
      'Rules for your answer:\n' +
        '1. Reply with ONE complete my_box.py in a single ```python code block (keep everything that already works).\n' +
        '2. Use only the box API described below and plain Python. No other imports, no while True loops, no time.sleep.\n' +
        '3. After the code, give at most three short bullets saying what you changed, in words a 15-year-old would use.',
    );
  } else if (input.kind === 'explain') {
    parts.push('Explain the selected lines to a high schooler in 3-5 short sentences. Do not rewrite the code.');
  } else {
    parts.push(
      'Design a sound. Reply with ONE JSON object in a ```json block using these fields: ' +
        'wave (sine|triangle|square|saw|noise), pitch (Hz), drop ({"octaves":n,"ms":n} or null), attack_ms, decay_ms, ' +
        'tone_hz (0 = off), volume (0-1), layer (null or {"wave","pitch","decay_ms","volume"}). Then one sentence on why it sounds that way.',
    );
  }
  const request = input.kind === 'fix' ? `Fix this error: ${input.error?.message ?? ''}` : input.request;
  parts.push(`## What the team wants\n${request.trim() || '(not written yet)'}`);
  if (input.kind === 'fix' && input.error) {
    parts.push(`## The error they got\n${input.error.message}\n\nTraceback:\n${input.error.traceback.trim()}`);
  }
  if (input.kind === 'explain' && input.selection) parts.push(`## Selected lines\n\`\`\`python\n${input.selection}\n\`\`\``);
  parts.push(`## Their project\n${summary(input.facts)}`);
  parts.push(`## Their my_box.py now\n\`\`\`python\n${input.code.trimEnd()}\n\`\`\``);
  parts.push(`## The box API\n${cheatSheet.trim()}`);
  return parts.join('\n\n');
}

// ---- Reading an ask that came over the network. Anything off-shape or too long gives null. ----

const KINDS = new Set<string>(['code', 'explain', 'sound', 'fix']);
type Obj = Record<string, unknown>;
const isObj = (x: unknown): x is Obj => typeof x === 'object' && x !== null && !Array.isArray(x);
const text = (x: unknown, max: number): x is string => typeof x === 'string' && x.length <= max;
const name = (x: unknown): x is string => text(x, LIMITS.name);

export function readFacts(x: unknown): ProjectFacts | null {
  if (!isObj(x)) return null;
  const { personality, sounds, pads, tempo, patterns, knobs, tilt, shake, swipes } = x;
  if (!name(personality) || !name(tilt) || !name(shake)) return null;
  if (!Array.isArray(sounds) || sounds.length > LIMITS.sounds || !sounds.every(name)) return null;
  if (!Array.isArray(pads) || pads.length > 16 || !pads.every((p) => p === null || name(p))) return null;
  if (!Number.isFinite(tempo) || !Number.isSafeInteger(patterns)) return null;
  if (!isObj(knobs) || !name(knobs.tone) || !name(knobs.decay) || !name(knobs.fx)) return null;
  if (!isObj(swipes) || !name(swipes.up) || !name(swipes.down) || !name(swipes.left) || !name(swipes.right)) return null;
  return {
    personality, tilt, shake,
    sounds: sounds as string[],
    pads: pads as (string | null)[],
    tempo: tempo as number,
    patterns: patterns as number,
    knobs: { tone: knobs.tone, decay: knobs.decay, fx: knobs.fx },
    swipes: { up: swipes.up, down: swipes.down, left: swipes.left, right: swipes.right },
  };
}

export function readAskInput(x: unknown): AskInput | null {
  if (!isObj(x)) return null;
  const { kind, request, code, selection, error } = x;
  if (typeof kind !== 'string' || !KINDS.has(kind)) return null;
  if (!text(request, LIMITS.request) || !text(code, LIMITS.code)) return null;
  const facts = readFacts(x.facts);
  if (!facts) return null;
  const input: AskInput = { kind: kind as AskKind, request, code, facts };
  if (kind === 'code' || kind === 'sound') {
    if (!request.trim()) return null;
  } else if (kind === 'explain') {
    if (!text(selection, LIMITS.selection) || !selection.trim()) return null;
    input.selection = selection;
  } else {
    if (!isObj(error) || !text(error.message, LIMITS.errorMessage) || !text(error.traceback, LIMITS.traceback)) return null;
    if (!error.message.trim()) return null;
    const line = error.line === null || Number.isSafeInteger(error.line) ? (error.line as number | null) : null;
    input.error = { message: error.message, traceback: error.traceback, line };
  }
  return input;
}
