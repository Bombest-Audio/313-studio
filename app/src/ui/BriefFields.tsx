// The community card (kickoff) and the three pitch lines (mission 7), on the Box page. Plain controlled inputs, no
// state of their own: the brief lives in the project. Spec: docs/superpowers/specs/2026-11-22-day-plan-enhancements-design.md
import { BRIEF_MAX, pitchWho, type Brief } from '../project/brief';
import { textOf } from './fromEvent';

type Line = { label: string; hint: string; value: string; set: (text: string) => Brief };

function Field(props: Line & { onBrief: (b: Brief) => void }) {
  return (
    <label class="slider" style={{ maxWidth: '480px' }}>
      <span>{props.label}</span>
      <input type="text" maxLength={BRIEF_MAX} value={props.value} onInput={(e) => props.onBrief(props.set(textOf(e)))} />
      <span class="hint">{props.hint}</span>
    </label>
  );
}

export function BriefFields(props: { brief: Brief; onBrief: (b: Brief) => void }) {
  const b = props.brief;
  const pitch = (key: keyof Brief['pitch']) => (text: string): Brief => ({ ...b, pitch: { ...b.pitch, [key]: text } });
  const card: Line[] = [
    { label: "Who it's for", hint: 'One real community you care about, like your block or a team.', value: b.community,
      set: (t) => ({ ...b, community: t }) },
    { label: 'One person in it', hint: 'Describe them. No real names.', value: b.person, set: (t) => ({ ...b, person: t }) },
    { label: 'What they need', hint: 'One sentence.', value: b.need, set: (t) => ({ ...b, need: t }) },
  ];
  const lines: Line[] = [
    // starts from the card until the team writes its own
    { label: "Who it's for (pitch)", hint: 'Who will use it.', value: pitchWho(b), set: pitch('who') },
    { label: 'The problem', hint: 'What it helps with.', value: b.pitch.problem, set: pitch('problem') },
    { label: 'What it sounds like', hint: 'Describe the sound in a few words.', value: b.pitch.sound, set: pitch('sound') },
  ];
  return (
    <>
      <h2>Who it's for</h2>
      <p class="hint">Your community card. Fill it in at the start, and read it again before the 2:00 sprint.</p>
      {card.map((line) => <Field key={line.label} {...line} onBrief={props.onBrief} />)}
      <h2>Your pitch</h2>
      <p class="hint">Three lines make a 60 second pitch. Write them in your own words.</p>
      {lines.map((line) => <Field key={line.label} {...line} onBrief={props.onBrief} />)}
    </>
  );
}
