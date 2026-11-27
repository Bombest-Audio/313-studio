// The Controls page: what each part of the box does. One page with a switcher, so the left menu stays short.
// Each section is the panel it always was; this file only picks which one shows.
import type { Project } from '../project/types';
import { hasNoSensors, lacksSensor, type Sensor } from '../project/sensors';
import { useStored } from '../state/useStored';
import { Addons } from './Addons';
import { Effects } from './Effects';
import { Hand } from './Hand';
import { Keys } from './Keys';
import { Knobs } from './Knobs';
import { Midi } from './Midi';
import { Moves } from './Moves';
import { Pads } from './Pads';
import { Screen } from './Screen';

export type Section = 'pads' | 'knobs' | 'keys' | 'moves' | 'hand' | 'effects' | 'screen' | 'midi' | 'addons';

export const SECTIONS: [Section, string][] = [
  ['pads', 'Pads'], ['knobs', 'Knobs'], ['keys', 'Keys'], ['moves', 'Moves'], ['hand', 'Hand'],
  ['effects', 'Effects'], ['screen', 'Screen'], ['midi', 'MIDI'], ['addons', 'Add-ons'],
];

/** The sections this box can use: Moves and Hand only with their sensor, Add-ons only on a box that may take one.
 *  A box that has not said which sensors it has keeps them all. */
export function sectionsFor(sensors: Sensor[] | null, plugged: string[]): [Section, string][] {
  return SECTIONS.filter(([id]) =>
    (id !== 'moves' || !lacksSensor(sensors, 'motion')) &&
    (id !== 'hand' || !lacksSensor(sensors, 'hand')) &&
    (id !== 'addons' || !hasNoSensors(sensors) || plugged.length > 0));
}

/** A stored section from an older app, or a bad value, falls back to the first one. */
export function fixSection(stored: unknown): Section {
  return SECTIONS.some(([id]) => id === stored) ? (stored as Section) : 'pads';
}

interface Props {
  project: Project;
  onChange: (path: string, value: unknown) => void;
  onPlay: (name: string) => void;
  pluggedAddons: string[];
  connected: boolean;
  sensors?: Sensor[] | null;     // built-in sensors the box reported; null when not known
}

export function Controls({ project, onChange, onPlay, pluggedAddons, connected, sensors }: Props) {
  const [stored, setSection] = useStored<Section>('controls_section', () => 'pads', fixSection);
  const shown = sectionsFor(sensors ?? null, pluggedAddons);
  const section = shown.some(([id]) => id === stored) ? stored : 'pads';   // a hidden section opens Pads instead
  return (
    <>
      <nav class="switcher" aria-label="Controls">
        {shown.map(([id, label]) => (
          <button key={id} aria-pressed={section === id} onClick={() => setSection(id)}>{label}</button>
        ))}
      </nav>
      {show(section, { project, onChange, onPlay, pluggedAddons, connected, sensors })}
    </>
  );
}

function show(section: Section, p: Props) {
  switch (section) {
    case 'pads': return <Pads project={p.project} onChange={p.onChange} onPlay={p.onPlay} />;
    case 'knobs': return <Knobs project={p.project} onChange={p.onChange} />;
    case 'keys': return <Keys />;
    case 'moves': return <Moves project={p.project} onChange={p.onChange} sensors={p.sensors} />;
    case 'hand': return <Hand project={p.project} onChange={p.onChange} sensors={p.sensors} />;
    case 'effects': return <Effects project={p.project} onChange={p.onChange} />;
    case 'screen': return <Screen project={p.project} onChange={p.onChange} />;
    case 'midi': return <Midi project={p.project} onChange={p.onChange} />;
    case 'addons': return <Addons plugged={p.pluggedAddons} connected={p.connected} />;
  }
}
