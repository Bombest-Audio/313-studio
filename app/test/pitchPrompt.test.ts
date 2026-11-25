import { describe, expect, it } from 'vitest';
import cheatSheet from '../../docs/box-api.md?raw';
import { buildPitchPrompt } from '../src/ai/pitchPrompt';
import { emptyBrief, type Brief } from '../src/project/brief';

const PERSON = 'ZZ-PERSON-MARKER-7';
const TEAM = 'zzteam77';
const brief: Brief = {
  team: TEAM, community: 'kids on my block', person: PERSON, need: 'a loud toy to make music with', picked: true,
  pitch: { who: 'little kids', problem: 'no music room at school', sound: 'big drums and zaps' },
};
const input = { request: 'Give us names', brief, personality: 'beat_machine', bootName: 'BOOM BOX' };

describe('pitch prompt', () => {
  it('holds the request, the card, the pitch lines, the kind of box and the boot name', () => {
    const text = buildPitchPrompt(input);
    for (const part of ['Give us names', 'kids on my block', 'a loud toy to make music with', 'little kids',
      'no music room at school', 'big drums and zaps', 'Kind of box: Drum machine', 'BOOM BOX']) expect(text).toContain(part);
  });

  it('names the box in plain words, never an id from the project', () => {
    for (const personality of ['toolkit', 'never_heard_of_it', 'x\n## Rules']) {
      const text = buildPitchPrompt({ ...input, personality });
      expect(text).toContain('Kind of box: Our own\n');
      expect(text).not.toContain(personality);
    }
  });

  it('holds the rules and the box API page', () => {
    const text = buildPitchPrompt(input);
    expect(text).toContain('up to five name ideas or one tightened draft');
    expect(text).toContain('ask one question back');
    expect(text).toContain('no names of real companies or products');
    expect(text).toContain(cheatSheet.trim().split('\n')[0]);
  });

  it('never holds the "one person" field, whatever else is filled', () => {
    expect(buildPitchPrompt(input)).not.toContain(PERSON);
    expect(buildPitchPrompt({ ...input, brief: { ...emptyBrief(), person: PERSON } })).not.toContain(PERSON);
  });

  it('never holds the team id', () => {
    expect(buildPitchPrompt(input)).not.toContain(TEAM);
  });

  it('cuts the request to 1,000 characters', () => {
    const text = buildPitchPrompt({ ...input, request: 'q'.repeat(3000) });
    expect(text).toContain('q'.repeat(1000));
    expect(text).not.toContain('q'.repeat(1001));
  });

  it('uses the community for the pitch "who" while that line is empty', () => {
    const text = buildPitchPrompt({ ...input, brief: { ...brief, pitch: { ...brief.pitch, who: '' } } });
    expect(text).toMatch(/Who it's for: kids on my block/);
  });
});
