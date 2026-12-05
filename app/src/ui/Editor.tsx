import { useEffect, useRef } from 'preact/hooks';
import { basicSetup, EditorView } from 'codemirror';
import { python } from '@codemirror/lang-python';
import { HighlightStyle, indentUnit, syntaxHighlighting } from '@codemirror/language';
import { tags } from '@lezer/highlight';
import { EditorState, StateEffect, StateField, type Extension } from '@codemirror/state';
import { Decoration, keymap, type DecorationSet, type ViewUpdate } from '@codemirror/view';
import { indentWithTab } from '@codemirror/commands';
import { autocompletion, type CompletionContext } from '@codemirror/autocomplete';
import { suggest } from '../errors/completions';

const theme = EditorView.theme(
  {
    '&': { color: '#dcd8ce', backgroundColor: '#0e1013' },
    '.cm-content': { caretColor: '#f2a93b' },
    '.cm-gutters': { backgroundColor: '#0e1013', color: '#5c6570', border: 'none' },
    '.cm-activeLine': { backgroundColor: 'rgba(242,169,59,0.06)' },
    '.cm-activeLineGutter': { backgroundColor: 'transparent', color: '#f2a93b' },
    '&.cm-focused .cm-selectionBackground, .cm-selectionBackground': { backgroundColor: 'rgba(127,178,229,0.25)' },
  },
  { dark: true },
);

// The default colors are for a white page. These are all 4.5:1 or better on #0e1013.
const colors = HighlightStyle.define([
  { tag: [tags.keyword, tags.operatorKeyword, tags.controlKeyword, tags.definitionKeyword, tags.moduleKeyword], color: '#f2a93b' },
  { tag: [tags.function(tags.definition(tags.variableName)), tags.definition(tags.variableName)], color: '#7fb2e5' },
  { tag: [tags.string, tags.special(tags.string)], color: '#8fce9b' },
  { tag: [tags.number, tags.bool, tags.null], color: '#e0b0f0' },
  { tag: tags.comment, color: '#9aa1ac' },
  { tag: tags.meta, color: '#9aa1ac' },
  { tag: tags.invalid, color: '#ff8a7a' },
]);

// Red background on the line where the box said the code crashed.
const setErrorLine = StateEffect.define<number | null>();
const errorLineField = StateField.define<DecorationSet>({
  create: () => Decoration.none,
  update(marks, tr) {
    for (const effect of tr.effects) {
      if (!effect.is(setErrorLine)) continue;
      const line = effect.value;
      if (line === null || line < 1 || line > tr.state.doc.lines) return Decoration.none;
      return Decoration.set([Decoration.line({ class: 'cm-error-line' }).range(tr.state.doc.line(line).from)]);
    }
    return tr.docChanged ? marks.map(tr.changes) : marks;
  },
  provide: (field) => EditorView.decorations.from(field),
});

function boxCompletions(context: CompletionContext) {
  const line = context.state.doc.lineAt(context.pos);
  const found = suggest(line.text.slice(0, context.pos - line.from));
  if (!found || (!found.names.length)) return null;
  return { from: context.pos - found.typed.length, options: found.names.map((label) => ({ label, type: 'property' })) };
}

/** Everything the editor is made of. Tab indents, as Python needs: without it Tab left the editor, so a team's next
 *  key press landed on the page. Esc, then Tab still moves on (CodeMirror's own way out), as the hint says. */
export function editorExtensions(onUpdate: (u: ViewUpdate) => void): Extension[] {
  return [
    basicSetup,
    keymap.of([indentWithTab]),
    python(),
    theme,
    syntaxHighlighting(colors),
    errorLineField,
    autocompletion({ override: [boxCompletions] }),
    EditorState.tabSize.of(4),
    indentUnit.of('    '),                 // Python's 4 spaces, as the error help says (not CodeMirror's 2)
    EditorView.updateListener.of(onUpdate),
  ];
}

export const TAB_HINT = 'Tab moves a line in. To leave the code with the keyboard, press Esc, then Tab.';

/** CodeMirror 6 Python editor with box.* suggestions and a marker on the line that crashed. */
export function Editor(props: {
  value: string;
  errorLine?: number | null;
  onChange: (v: string) => void;
  onSelection?: (text: string) => void;
}) {
  const host = useRef<HTMLDivElement>(null);
  const view = useRef<EditorView | null>(null);
  const latest = useRef(props);
  latest.current = props;

  useEffect(() => {
    view.current = new EditorView({
      parent: host.current!,
      state: EditorState.create({
        doc: props.value,
        extensions: editorExtensions((u) => {
          if (u.docChanged) latest.current.onChange(u.state.doc.toString());
          if (u.selectionSet) {
            const r = u.state.selection.main;
            latest.current.onSelection?.(u.state.sliceDoc(r.from, r.to));
          }
        }),
      }),
    });
    return () => view.current?.destroy();
  }, []);

  // Outside changes (accepting changes from the team's AI chat, a one-click fix) replace the document.
  useEffect(() => {
    const v = view.current;
    if (v && v.state.doc.toString() !== props.value) {
      v.dispatch({ changes: { from: 0, to: v.state.doc.length, insert: props.value } });
    }
  }, [props.value]);

  useEffect(() => {
    view.current?.dispatch({ effects: setErrorLine.of(props.errorLine ?? null) });
  }, [props.errorLine]);

  return (
    <>
      <div class="editor" ref={host} />
      <span class="hint">{TAB_HINT}</span>
    </>
  );
}
