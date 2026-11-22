// The team's community card and pitch lines, kept in project.json as "brief" (docs/project-format.md).
// App data only: the box keeps it and ignores it. Imported files can hold anything, so every read goes through readBrief.
import type { Project } from './types';

export interface Brief {
  community: string;
  person: string;                                  // described, not named; never put in any prompt
  need: string;
  picked: boolean;                                 // the team clicked a starting point card (mission 6)
  pitch: { who: string; problem: string; sound: string };
}

/** Longest text a brief field keeps. */
export const BRIEF_MAX = 80;

export function emptyBrief(): Brief {
  return { community: '', person: '', need: '', picked: false, pitch: { who: '', problem: '', sound: '' } };
}

const obj = (v: unknown): Record<string, unknown> => (v && typeof v === 'object' && !Array.isArray(v) ? (v as Record<string, unknown>) : {});
const text = (v: unknown) => (typeof v === 'string' ? v.slice(0, BRIEF_MAX) : '');

/** A safe brief from any value: strings cut to BRIEF_MAX, everything else empty. */
export function readBrief(raw: unknown): Brief {
  const b = obj(raw);
  const pitch = obj(b.pitch);
  return {
    community: text(b.community),
    person: text(b.person),
    need: text(b.need),
    picked: b.picked === true,
    pitch: { who: text(pitch.who), problem: text(pitch.problem), sound: text(pitch.sound) },
  };
}

export const briefOf = (p: Project): Brief => readBrief(p.brief);

/** The pitch's "who it's for" line: the card's community until the team writes its own. */
export const pitchWho = (b: Brief): string => b.pitch.who || b.community;
