// Shows the panel the team picked in the left menu. All state and actions come in as props from app.tsx.
import type { FriendlyError } from '../errors/friendly';
import type { AiLogEntry } from '../ai/promptPack';
import type { Project, SoundRecipe } from '../project/types';
import type { Hand as HandAction } from '../serial/link';
import { Addons } from './Addons';
import { Beat } from './Beat';
import { Box } from './Box';
import { Code, type AiDraft } from './Code';
import { Effects } from './Effects';
import { Hand } from './Hand';
import { Keys } from './Keys';
import { Knobs } from './Knobs';
import type { Live } from './live';
import { LiveBox } from './LiveBox';
import { Midi } from './Midi';
import { Moves } from './Moves';
import { Pads } from './Pads';
import { Screen } from './Screen';
import { Sounds } from './Sounds';

export type Panel =
  | 'play' | 'sounds' | 'pads' | 'beat' | 'knobs' | 'keys' | 'moves'
  | 'hand' | 'effects' | 'screen' | 'midi' | 'addons' | 'code' | 'box';

export const PANELS: [Panel, string][] = [
  ['play', 'Play'], ['sounds', 'Sounds'], ['pads', 'Pads'], ['beat', 'Beat'], ['knobs', 'Knobs'],
  ['keys', 'Keys'], ['moves', 'Moves'], ['hand', 'Hand'], ['effects', 'Effects'], ['screen', 'Screen'],
  ['midi', 'MIDI'], ['addons', 'Add-ons'], ['code', 'Code'], ['box', 'Box'],
];

export interface PanelViewProps {
  panel: Panel;
  project: Project;
  live: Live;
  code: string;
  connected: boolean;
  pluggedAddons: string[];
  boxNote: string;
  consoleText: string;
  error: (FriendlyError & { traceback: string }) | null;
  busy: string | null;
  aiLog: AiLogEntry[];
  aiDraft: AiDraft;
  canGoBack: boolean;
  onChange: (path: string, value: unknown) => void;
  onPlay: (name: string) => void;
  onCode: (code: string) => void;
  onRun: () => void;
  onGoBack: () => void;
  onClearError: () => void;
  onLog: (entry: AiLogEntry) => void;
  onAiDraft: (change: Partial<AiDraft>) => void;
  onRecordOnBox: (name: string) => void;
  onAddSound: (name: string, recipe: SoundRecipe) => void;
  onClip: (name: string, wav: Uint8Array) => void;
  onAskSound: (request: string, accepted: boolean) => void;
  onBeatTransport: (action: 'play' | 'stop') => void;
  onHand?: (hand: HandAction) => void;
  onExportProject: () => string | null;
  onImportProject: (text: string) => string | null;
  onExportAiLog: () => void;
}

export function PanelView(p: PanelViewProps) {
  const { project, onChange } = p;
  switch (p.panel) {
    case 'play':
      return <LiveBox
          project={project} live={p.live} onHand={p.onHand}
          onPad={(n) => project.pads[n] && p.onPlay(project.pads[n]!)}
        />;
    case 'sounds':
      return (
        <Sounds
          project={project} onChange={onChange} onPlay={p.onPlay} connected={p.connected} code={p.code}
          boxNote={p.boxNote} onRecordOnBox={p.onRecordOnBox} onAddSound={p.onAddSound}
          onClip={p.onClip} onAsk={p.onAskSound}
        />
      );
    case 'pads':
      return <Pads project={project} onChange={onChange} onPlay={p.onPlay} />;
    case 'beat':
      return <Beat project={project} step={p.live.step} onChange={onChange} onTransport={p.onBeatTransport} />;
    case 'knobs':
      return <Knobs project={project} onChange={onChange} />;
    case 'keys':
      return <Keys />;
    case 'moves':
      return <Moves project={project} onChange={onChange} />;
    case 'hand':
      return <Hand project={project} onChange={onChange} />;
    case 'effects':
      return <Effects project={project} onChange={onChange} />;
    case 'screen':
      return <Screen project={project} onChange={onChange} />;
    case 'midi':
      return <Midi project={project} onChange={onChange} />;
    case 'addons':
      return <Addons plugged={p.pluggedAddons} connected={p.connected} />;
    case 'code':
      return (
        <Code
          project={project} code={p.code} onCode={p.onCode} onRun={p.onRun} busy={p.busy}
          connected={p.connected} consoleText={p.consoleText} error={p.error} onClearError={p.onClearError}
          log={p.aiLog} onLog={p.onLog} canGoBack={p.canGoBack} onGoBack={p.onGoBack}
          draft={p.aiDraft} onDraft={p.onAiDraft}
        />
      );
    case 'box':
      return (
        <Box
          project={project} aiCount={p.aiLog.length} onChange={onChange} onExport={p.onExportProject}
          onImport={p.onImportProject} onLoadCode={p.onCode} onExportAiLog={p.onExportAiLog}
        />
      );
  }
}
