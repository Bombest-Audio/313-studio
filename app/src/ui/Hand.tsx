import type { Project } from '../project/types';
import { ActionPicker } from './Moves';
import { MappingEditor } from './MappingEditor';
import { actionCode } from '../project/options';
import { ShowCode } from './ShowCode';
import { checkedOf } from './fromEvent';

const SWIPES = [
  ['swipe_up', 'Swipe up'],
  ['swipe_down', 'Swipe down'],
  ['swipe_left', 'Swipe left'],
  ['swipe_right', 'Swipe right'],
] as const;

export function Hand(props: { project: Project; onChange: (path: string, value: unknown) => void }) {
  const { hand } = props.project;
  return (
    <>
      <h1>Hand</h1>
      <p class="hint">Wave a hand over the window on the box.</p>
      <div class="grid2">
        {SWIPES.map(([key, label]) => (
          <ActionPicker key={key} label={label} value={hand[key]} onChange={(a) => props.onChange(`hand.${key}`, a)} />
        ))}
      </div>
      <MappingEditor title="Hand distance" mapping={hand.distance} onChange={(m) => props.onChange('hand.distance', m)} />
      <label class="row">
        <input
          type="checkbox"
          checked={hand.colour === 'pick_kit'}
          onChange={(e) => props.onChange('hand.colour', checkedOf(e) ? 'pick_kit' : 'none')}
        />
        Hold a coloured card near the window to pick a sound kit
      </label>
      <ShowCode lines={[
        '@box.on_swipe("up")',
        'def swiped_up():',
        `    ${actionCode(hand.swipe_up)}`,
        '',
        'box.hand.distance()   # 0.0 far, 1.0 close',
      ]} />
    </>
  );
}
