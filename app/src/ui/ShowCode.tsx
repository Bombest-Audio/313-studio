import { useState } from 'preact/hooks';

/** Every simple-mode panel ends with this: the same change, as the code it becomes. */
export function ShowCode(props: { lines: string[] }) {
  const [open, setOpen] = useState(false);
  return (
    <>
      <label class="row"><input type="checkbox" checked={open} onChange={() => setOpen(!open)} /> Show the code</label>
      {open && <pre class="code">{props.lines.join('\n')}</pre>}
    </>
  );
}
