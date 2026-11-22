import { MISSIONS, nextMission, type MissionState } from '../missions/missions';

/** The seven missions, ticked off by the app itself. Shows what is left for the next one. */
export function MissionsRail(props: { state: MissionState; earned: number[] }) {
  const next = nextMission(props.state, props.earned);
  return (
    <section class="missions" aria-label="Missions">
      <h2>Missions</h2>
      <ol>
        {MISSIONS.map((m) => {
          const done = props.earned.includes(m.id) || m.done(props.state);
          return (
            <li
            key={m.id} class={done ? 'done' : next?.id === m.id ? 'next' : ''}
            aria-label={`Mission ${m.id}: ${m.title}${done ? ', done' : ''}`}
          >
              <span class="tick" aria-hidden="true">{done ? '✓' : m.id}</span>{m.title}
            </li>
          );
        })}
      </ol>
      {next ? (
        <p class="hint"><b>{next.goal}</b><br />{next.hint(props.state)}</p>
      ) : (
        <p class="hint"><b>All seven done.</b> Time to demo.</p>
      )}
    </section>
  );
}
