// The team's id, community card and pitch lines, kept in project.json as "brief" (docs/project-format.md).
// App data only: the box keeps it and ignores it. Imported files can hold anything, so every read goes through readBrief.
import type { Project } from './types';

export interface Brief {
  team: string;                                    // the team's id, or '' until the app needs one; never put in any prompt
  community: string;
  person: string;                                  // described, not named; never put in any prompt
  need: string;
  picked: boolean;                                 // the team clicked a starting point card (mission 6)
  pitch: { who: string; problem: string; sound: string };
}

const TEAM_LENGTH = 8;
const TEAM_ID = /^[A-Za-z0-9]{8}$/;
const TEAM_LETTERS = 'abcdefghijklmnopqrstuvwxyz0123456789';

/** True for an id newTeamId could have made. */
export const isTeamId = (v: unknown): v is string => typeof v === 'string' && TEAM_ID.test(v);

/** 8 random letters and digits: how the app knows whose work a box holds. Each save to a real box gets one too
 *  (boxWork.ts), so the app also knows which save it is. */
export function newTeamId(): string {
  return Array.from(crypto.getRandomValues(new Uint8Array(TEAM_LENGTH)), (n) => TEAM_LETTERS[n % TEAM_LETTERS.length]).join('');
}

/** Longest text a brief field keeps. */
export const BRIEF_MAX = 80;

export function emptyBrief(): Brief {
  return { team: '', community: '', person: '', need: '', picked: false, pitch: { who: '', problem: '', sound: '' } };
}

const obj = (v: unknown): Record<string, unknown> => (v && typeof v === 'object' && !Array.isArray(v) ? (v as Record<string, unknown>) : {});
const text = (v: unknown) => (typeof v === 'string' ? v.slice(0, BRIEF_MAX) : '');

/** A safe brief from any value: strings cut to BRIEF_MAX, everything else empty. */
export function readBrief(raw: unknown): Brief {
  const b = obj(raw);
  const pitch = obj(b.pitch);
  return {
    team: isTeamId(b.team) ? b.team : '',
    community: text(b.community),
    person: text(b.person),
    need: text(b.need),
    picked: b.picked === true,
    pitch: { who: text(pitch.who), problem: text(pitch.problem), sound: text(pitch.sound) },
  };
}

/** An imported project as this Chromebook keeps it. A team id made here stays: two teams that load one file must not
 *  become the same team. A Chromebook with no id yet takes the file's, so a team can move to another Chromebook. */
export function importedHere(file: Project, current: Project): Project {
  const { team } = briefOf(current);
  return team ? { ...file, brief: { ...briefOf(file), team } } : file;
}

/** The project with `team` as its id. A project that has an id keeps it. */
export function withTeam(project: Project, team: string): Project {
  const brief = briefOf(project);
  return brief.team ? project : { ...project, brief: { ...brief, team } };
}

export const briefOf = (p: Project): Brief => readBrief(p.brief);

/** The pitch's "who it's for" line: the card's community until the team writes its own. */
export const pitchWho = (b: Brief): string => b.pitch.who || b.community;
