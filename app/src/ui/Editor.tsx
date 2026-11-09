import { useEffect, useRef } from 'preact/hooks';
import { basicSetup, EditorView } from 'codemirror';
import { python } from '@codemirror/lang-python';
import { EditorState } from '@codemirror/state';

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

/** CodeMirror 6 Python editor. TODO(week 2): box.* autocomplete from docs/box-api.md, error-line marker. */
export function Editor(props: { value: string; onChange: (v: string) => void; onSelection?: (text: string) => void }) {
  const host = useRef<HTMLDivElement>(null);
  const view = useRef<EditorView | null>(null);
  const latest = useRef(props);
  latest.current = props;

  useEffect(() => {
    view.current = new EditorView({
      parent: host.current!,
      state: EditorState.create({
        doc: props.value,
        extensions: [
          basicSetup,
          python(),
          theme,
          EditorState.tabSize.of(4),
          EditorView.updateListener.of((u) => {
            if (u.docChanged) latest.current.onChange(u.state.doc.toString());
            if (u.selectionSet) {
              const r = u.state.selection.main;
              latest.current.onSelection?.(u.state.sliceDoc(r.from, r.to));
            }
          }),
        ],
      }),
    });
    return () => view.current?.destroy();
  }, []);

  // Outside changes (accepting Gemini's code, a one-click fix) replace the document.
  useEffect(() => {
    const v = view.current;
    if (v && v.state.doc.toString() !== props.value) {
      v.dispatch({ changes: { from: 0, to: v.state.doc.length, insert: props.value } });
    }
  }, [props.value]);

  return <div class="editor" ref={host} />;
}
