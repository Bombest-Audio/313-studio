// The code editor on the Code page. Python needs indents, and Tab used to leave the editor instead of making one.
import { describe, expect, it } from 'vitest';
import { EditorState } from '@codemirror/state';
import { keymap } from '@codemirror/view';
import { indentMore, insertNewlineAndIndent } from '@codemirror/commands';
import type { Transaction } from '@codemirror/state';
import { editorExtensions, TAB_HINT } from '../src/ui/Editor';

const keysOf = (state: EditorState) => state.facet(keymap).flat().map((b) => b.key);

describe('the code editor', () => {
  it('indents on Tab and Shift+Tab', () => {
    const state = EditorState.create({ doc: 'import box\n', extensions: editorExtensions(() => {}) });
    const tab = state.facet(keymap).flat().find((b) => b.key === 'Tab');
    expect(tab).toBeDefined();
    expect(tab!.shift).toBeDefined();
    expect(keysOf(state)).toContain('Tab');
  });

  // Tab and Enter used CodeMirror's 2 spaces, so a line typed into the starter's 4-space blocks broke the indent.
  it('moves a line in by 4 spaces, and starts a def body 4 spaces in', () => {
    const run = (doc: string, at: number, command: typeof indentMore) => {
      let state = EditorState.create({ doc, selection: { anchor: at }, extensions: editorExtensions(() => {}) });
      command({ state, dispatch: (tr: Transaction) => { state = tr.state; } });
      return state.doc.toString();
    };
    expect(run('x = 1', 0, indentMore)).toBe('    x = 1');
    expect(run('def f(n):', 9, insertNewlineAndIndent)).toBe('def f(n):\n    ');
  });

  it('says how to leave it with the keyboard, in plain words', () => {
    expect(TAB_HINT).toMatch(/Esc, then Tab/);
    expect(TAB_HINT).not.toMatch(/[\u2013\u2014]/);
  });
});
