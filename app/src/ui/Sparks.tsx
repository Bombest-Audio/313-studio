// Idea sparks on the Box page: music products a team could make. Copying an ask changes nothing in the project.
import { useState } from 'preact/hooks';
import { PART_WORDS, sparksFor } from '../ideas/sparks';
import type { Sensor } from '../project/sensors';

export function Sparks(props: { sensors: Sensor[] | null }) {
  const sparks = sparksFor(props.sensors);
  const [note, setNote] = useState<{ at: number; text: string } | null>(null);

  async function copy(i: number) {
    try {
      await navigator.clipboard.writeText(sparks[i].ask);
      setNote({ at: i, text: 'Copied. Paste it into "What do you want?" on the Code page.' });
    } catch {
      setNote({ at: i, text: 'Copy did not work here. Select the ask and press Ctrl+C.' });
    }
  }

  return (
    <>
      <h2>Idea sparks</h2>
      <p class="hint">Music products you could make. They are ideas, not settings: nothing changes until you build it.</p>
      <ul class="grid2 sparks">
        {sparks.map((s, i) => (
          <li key={s.name} class="card">
            <b>{s.name}</b>
            <span class="hint">For: {s.who}</span>
            <span class="hint">Uses: {s.parts.map((p) => PART_WORDS[p]).join(', ')}</span>
            {s.first && <span class="hint">First: {s.first}</span>}
            <span>Ask: "{s.ask}"</span>
            <button class="btn" onClick={() => copy(i)}>Copy this ask</button>
            {note?.at === i && <span class="hint" role="status">{note.text}</span>}
          </li>
        ))}
      </ul>
    </>
  );
}
