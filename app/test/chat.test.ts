import { describe, expect, it, vi } from 'vitest';
import { readFileSync } from 'node:fs';
import { answerView, copyChatPrompt, copyText, EMPTY_CHAT, type ChatDraft, type PatchDraft } from '../src/ai/chatDraft';
import { lineDiff } from '../src/ai/promptPack';
import { acceptedCount, askedEntry, exportAiLog, markUsed, readAiLog } from '../src/ai/aiLog';

const CODE = 'import box\n';
const ANSWER = 'Here you go.\n```python\nimport box\n\n@box.on_shake\ndef s():\n    box.beat.stop()\n```\n- stops the beat';

describe('a pasted answer', () => {
  it('shows nothing until something is pasted', () => {
    expect(answerView('code', '  ', CODE).kind).toBe('empty');
  });

  it('becomes a diff of its python block, with its words beside it', () => {
    const view = answerView('code', ANSWER, CODE);
    expect(view.kind).toBe('diff');
    if (view.kind !== 'diff') return;
    expect(view.code).toBe('import box\n\n@box.on_shake\ndef s():\n    box.beat.stop()\n');
    expect(view.added).toBe(4);
    expect(view.removed).toBe(0);
    expect(view.words).toContain('stops the beat');
    expect(answerView('fix', ANSWER, CODE).kind).toBe('diff');
  });

  it('offers nothing to accept when the code was cut off, is missing or is the same', () => {
    const cut = answerView('code', '```python\nimport box\n@box.on_', CODE);
    expect(cut).toMatchObject({ kind: 'none' });
    if (cut.kind === 'none') expect(cut.message).toContain('cut off');
    const words = answerView('code', 'Which pad do you mean?', CODE);
    expect(words).toMatchObject({ kind: 'none', words: 'Which pad do you mean?' });
    if (words.kind === 'none') expect(words.message).toContain("team's AI chat");
    expect(answerView('code', '```python\nimport box\n```', CODE).kind).toBe('none');
  });

  it('keeps the common lines when a long draft would require an expensive diff', () => {
    const lines = Array.from({ length: 1400 }, (_, i) => `# line ${i}`);
    const edited = [...lines];
    edited[700] = '# one changed line';
    const diff = lineDiff(lines.join('\n'), edited.join('\n'));
    expect(diff.filter((row) => row.type !== 'same')).toEqual([
      { type: 'del', text: lines[700] }, { type: 'add', text: edited[700] },
    ]);
  });

  it('is shown as text for an explanation, never as a diff', () => {
    expect(answerView('explain', ANSWER, CODE)).toEqual({ kind: 'text', words: 'Here you go.\n- stops the beat' });
    expect(answerView('explain', 'It stops the beat.', CODE)).toEqual({ kind: 'text', words: 'It stops the beat.' });
  });
});

describe('copying a prompt', () => {
  it('says whether the clipboard took it', async () => {
    const seen: string[] = [];
    expect(await copyText('hi', { writeText: async (t: string) => { seen.push(t); } })).toBe(true);
    expect(seen).toEqual(['hi']);
    expect(await copyText('hi', { writeText: async () => { throw new Error('blocked'); } })).toBe(false);
    expect(await copyText('hi', undefined)).toBe(false);
  });
  it('logs one pending copy and ignores an older clipboard completion', async () => {
    const resolve: Array<() => void> = [];
    vi.stubGlobal('navigator', { clipboard: { writeText: () => new Promise<void>((done) => resolve.push(done)) } });
    try {
      let draft: ChatDraft = EMPTY_CHAT;
      const patch: PatchDraft<ChatDraft> = (change) => {
        draft = { ...draft, ...(typeof change === 'function' ? change(draft) : change) };
      };
      const onLog = vi.fn();
      const earlier = copyChatPrompt('first', draft, patch, onLog, 'code', 'first');
      await copyChatPrompt('first', draft, patch, onLog, 'code', 'first');
      const later = copyChatPrompt('second', draft, patch, onLog, 'code', 'second');
      resolve[1]();
      await later;
      resolve[0]();
      await earlier;
      expect(onLog).toHaveBeenCalledTimes(2);
      expect(draft.copy).toEqual({ prompt: 'second', copied: true });
      expect(draft.entryId).toBe(onLog.mock.calls[1][0].id);
    } finally {
      vi.unstubAllGlobals();
    }
  });

});

describe('the AI log for the team AI chat', () => {
  it('logs a copied prompt as asked, then marks that same entry used on accept', () => {
    let log = [askedEntry('code', 'shake to stop', 'id-1')];
    expect(acceptedCount(log)).toBe(0);
    log = markUsed(log, 'id-1', { kind: 'code', request: 'shake to stop', added: 4, removed: 1 });
    expect(log).toHaveLength(1);
    expect(log[0]).toMatchObject({ accepted: true, added: 4, removed: 1, id: 'id-1' });
    expect(acceptedCount(log)).toBe(1);
    expect(exportAiLog('Team', log)).toContain('Used the answer: 4 lines added, 1 removed.');
  });

  it('still counts an accepted answer when its entry is gone', () => {
    const log = markUsed([askedEntry('code', 'a', 'id-1')], 'id-2', { kind: 'code', request: 'b', added: 2, removed: 0 });
    expect(log).toHaveLength(2);
    expect(log[1]).toMatchObject({ kind: 'code', request: 'b', accepted: true, added: 2 });
    expect(markUsed([], null, { kind: 'sound', request: 'kick', added: 0, removed: 0 })).toHaveLength(1);
  });

  it('counts an explanation as asked and read, not as a used answer', () => {
    const log = [askedEntry('explain', 'Explain: box.beat.stop()', 'id-1')];
    expect(acceptedCount(log)).toBe(0);
    expect(exportAiLog('Team', log)).toContain('Read the explanation.');
  });

  it('keeps the entry id through a stored or imported log', () => {
    const back = readAiLog(JSON.parse(JSON.stringify([askedEntry('sound', 'kick', 'id-9')])));
    expect(back[0].id).toBe('id-9');
    expect(acceptedCount(markUsed(back, 'id-9', { kind: 'sound', request: 'kick', added: 0, removed: 0 }))).toBe(1);
  });
});

describe('the pages', () => {
  const text = (path: string) => new TextDecoder().decode(readFileSync(new URL(path, import.meta.url)));

  it('use the labels the lessons teach', () => {
    const code = text('../src/ui/Code.tsx');
    for (const label of [
      "Get help from your team's AI chat", 'Write code', 'Explain the selected lines', 'Fix my error', 'What do you want?',
      "Copy prompt for your team's AI chat", 'Paste the answer here', 'Show the changes', 'Accept changes', 'Back to last working',
    ]) expect(code, label).toContain(label);
    const sounds = text('../src/ui/Sounds.tsx');
    for (const label of ["Copy sound prompt for your team's AI chat", 'Paste the sound recipe here', 'Add this sound']) {
      expect(sounds, label).toContain(label);
    }
  });

  it('keep the drafts in the app, not in a panel, so switching panels loses nothing', () => {
    for (const file of ['Code', 'Sounds']) {
      const source = text(`../src/ui/${file}.tsx`);
      for (const local of ['const [pasted', 'const [idea', 'const [request', 'const [copy']) {
        expect(source, `${file}.tsx holds ${local}`).not.toContain(local);
      }
    }
    const shell = text('../src/app.tsx');
    expect(shell).toContain('setAiDraft');
    expect(shell).toContain('setSoundDraft');
  });

  it('send nothing over the network and name no AI product', () => {
    for (const file of ['ui/Code.tsx', 'ui/Sounds.tsx', 'ai/chatDraft.ts', 'ai/packText.ts', 'ai/promptPack.ts', 'app.tsx']) {
      const source = text(`../src/${file}`);
      expect(source, file).not.toMatch(/fetch\(|\/api\/|team code/i);
      expect(source, file).not.toMatch(/Anthropic|Claude|OpenAI|ChatGPT|Gemini/);
    }
  });
});
