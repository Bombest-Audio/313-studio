import { describe, expect, it } from 'vitest';
import { readFileSync } from 'node:fs';
import { codeReplyNote, EMPTY_DRAFT, replyView, runHelper, SENDS_NOTICE, THINKING, type HelperDraft } from '../src/ai/helperDraft';
import { projectFacts, type AskInput } from '../src/ai/packText';
import { starter } from '../src/project/starter';

const ok = () => ({ kind: 'code', request: 'x', code: 'y', facts: projectFacts(starter()) }) as AskInput;
const answer = (status: number, data: unknown) => (async () => new Response(JSON.stringify(data), { status })) as typeof fetch;

/** Stands in for the app's setter: a draft that lives outside any panel. */
function app() {
  const state: { draft: HelperDraft; seen: string[] } = { draft: { ...EMPTY_DRAFT }, seen: [] };
  const update = (change: Partial<HelperDraft>) => {
    state.draft = { ...state.draft, ...change };
    state.seen.push(state.draft.note);
  };
  return { state, update };
}

describe('running an ask', () => {
  it('shows "thinking", then the answer, then stops asking', async () => {
    const { state, update } = app();
    const worked = await runHelper(update, { team: 'T', build: ok, fetch: answer(200, { reply: 'hello' }), onReply: (reply) => ({ reply }) });
    expect(worked).toBe(true);
    expect(state.seen[0]).toBe(THINKING);
    expect(state.draft).toMatchObject({ reply: 'hello', note: '', asking: false });
  });

  it('keeps the draft it was given: only the fields it changes move', async () => {
    const { state, update } = app();
    update({ request: 'shake to stop', explanation: 'old' });
    await runHelper(update, { team: 'T', build: ok, fetch: answer(200, { reply: 'new' }), onReply: (reply) => ({ reply }) });
    expect(state.draft).toMatchObject({ request: 'shake to stop', explanation: 'old', reply: 'new' });
  });

  it('shows the server message and stops asking when the helper says no', async () => {
    const { state, update } = app();
    const worked = await runHelper(update, { team: 'T', build: ok, fetch: answer(429, { error: 'Ask a mentor.' }), onReply: (reply) => ({ reply }) });
    expect(worked).toBe(false);
    expect(state.draft).toMatchObject({ note: 'Ask a mentor.', asking: false, reply: '' });
  });

  it('never leaves "Thinking about it" up when an imported project cannot be read', async () => {
    const { state, update } = app();
    const worked = await runHelper(update, {
      team: 'T',
      build: () => { throw new TypeError('p.moves is undefined'); },
      onReply: (reply) => ({ reply }),
    });
    expect(worked).toBe(false);
    expect(state.draft.asking).toBe(false);
    expect(state.draft.note).not.toBe(THINKING);
    expect(state.draft.note).toContain('Copy prompt');
  });

  it('never leaves "Thinking about it" up when something unexpected throws', async () => {
    const { state, update } = app();
    const worked = await runHelper(update, { team: 'T', build: ok, fetch: answer(200, { reply: 'x' }), onReply: () => { throw new Error('boom'); } });
    expect(worked).toBe(false);
    expect(state.draft).toMatchObject({ asking: false });
    expect(state.draft.note).not.toBe(THINKING);
  });

  it('builds an ask from a project with a section missing, then sends it', async () => {
    const { state, update } = app();
    const p = starter() as unknown as Record<string, unknown>;
    delete p.moves;
    delete p.hand;
    const worked = await runHelper(update, {
      team: 'T', build: () => ({ ...ok(), facts: projectFacts(p as never) }),
      fetch: answer(200, { reply: 'fine' }), onReply: (reply) => ({ reply }),
    });
    expect(worked).toBe(true);
    expect(state.draft.reply).toBe('fine');
  });
});

describe('the status line for an answer', () => {
  it('says there is code to check, that the answer was cut off, or that it was only words', () => {
    expect(codeReplyNote('```python\nimport box\n```')).toContain('accept or discard');
    expect(codeReplyNote('```python\nimport box\n@box.on_')).toContain('cut off');
    expect(codeReplyNote('Which pad do you mean?')).toContain('in words');
    expect(codeReplyNote('Which pad do you mean?')).not.toContain('check the changes');
  });
});

describe('which answer is shown, and what can clear it', () => {
  const noCode = 'Which pad do you mean?';
  const draft = (over: Partial<HelperDraft>) => ({ ...EMPTY_DRAFT, ...over });

  it('shows the "no code" card only for an answer the helper set', () => {
    const v = replyView(draft({ reply: noCode, source: 'helper' }));
    expect(v).toMatchObject({ card: true, hint: false, code: null, words: noCode });
  });
  it('shows no card for text typed or pasted into the paste box, at most a quiet hint', () => {
    for (const text of ['w', 'Which pad', noCode]) {
      expect(replyView(draft({ pasted: text, source: 'paste' })).card, text).toBe(false);
    }
    expect(replyView(draft({ pasted: noCode, source: 'paste' })).hint).toBe(true);
    expect(replyView(draft({ pasted: '', source: 'paste' }))).toMatchObject({ card: false, hint: false });
  });
  it('shows a diff source for either answer, and none for an empty one', () => {
    const code = '```python\nimport box\n```';
    expect(replyView(draft({ reply: code, source: 'helper' })).code).toBe('import box\n');
    expect(replyView(draft({ pasted: code, source: 'paste' })).code).toBe('import box\n');
    expect(replyView(draft({}))).toMatchObject({ code: null, card: false, hint: false });
  });
  it('keeps the paste box when a helper answer arrives or is closed', async () => {
    const { state, update } = app();
    update({ pasted: 'my pasted answer', source: 'paste' });
    await runHelper(update, { team: 'T', build: ok, fetch: answer(200, { reply: noCode }), onReply: (reply) => ({ reply, source: 'helper' }) });
    expect(state.draft).toMatchObject({ pasted: 'my pasted answer', reply: noCode, source: 'helper' });
    expect(replyView(state.draft).card).toBe(true);
    update({ reply: '' });                                  // the card's Close
    expect(state.draft.pasted).toBe('my pasted answer');
  });
});

describe('what the panels tell students about privacy', () => {
  const text = (path: string) => new TextDecoder().decode(readFileSync(new URL(path, import.meta.url)));

  it('says what asking sends, including the team code, and does not claim nothing else leaves', () => {
    for (const part of ['my_box.py', 'team code', 'sound names', 'pad', 'tempo', 'patterns', 'knob', 'tilt', 'shake', 'swipe', 'error', 'selected lines', 'recordings']) {
      expect(SENDS_NOTICE, part).toContain(part);
    }
    expect(SENDS_NOTICE).not.toContain('Nothing else');
  });

  it('mentions every project fact the ask carries', () => {
    const words: Record<string, string> = {
      personality: 'starting point', sounds: 'sound names', pads: 'pad', tempo: 'tempo', patterns: 'patterns',
      knobs: 'knob', tilt: 'tilt', shake: 'shake', swipes: 'swipe',
    };
    const keys = Object.keys(projectFacts(starter()));
    expect(keys.sort()).toEqual(Object.keys(words).sort());
    for (const key of keys) expect(SENDS_NOTICE, key).toContain(words[key]);
  });

  it('is written in sentences under 25 words', () => {
    for (const sentence of SENDS_NOTICE.split(/(?<=\.)\s+/)) expect(sentence.split(/\s+/).length, sentence).toBeLessThan(25);
  });

  it('shows that notice on both the Code and the Sounds panels, and no false line anywhere', () => {
    expect(text('../src/ui/Code.tsx')).toContain('SENDS_NOTICE');
    expect(text('../src/ui/Code.tsx')).not.toMatch(/onClick=\{\(\) => onDraft\(\{ (reply|pasted): '', source/);
    expect(text('../src/ui/Sounds.tsx')).toContain('SENDS_NOTICE');
    for (const file of ['Code', 'Sounds', 'Box']) {
      const source = text(`../src/ui/${file}.tsx`);
      expect(source).not.toContain('Nothing else leaves');
      expect(source).not.toMatch(/It stays on this Chromebook/);
    }
  });
});

describe('the helper state lives in the app, not in a panel', () => {
  const text = (path: string) => new TextDecoder().decode(readFileSync(new URL(path, import.meta.url)));

  it('keeps no draft, note or asking flag in the Code or Sounds panel, so switching panels loses nothing', () => {
    for (const file of ['Code', 'Sounds']) {
      const source = text(`../src/ui/${file}.tsx`);
      for (const local of ['const [note', 'const [asking', 'const [reply', 'const [idea', 'const [request', 'const [explanation']) {
        expect(source, `${file}.tsx holds ${local}`).not.toContain(local);
      }
    }
    const shell = text('../src/app.tsx');
    expect(shell).toContain('setAiDraft');
    expect(shell).toContain('setSoundDraft');
  });
});
