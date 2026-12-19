// Shows the page the team picked in the left menu. All state and actions come in as props from app.tsx.
// Six pages: what the box does part by part lives on one Controls page (Controls.tsx), so the menu stays short.
import type { FriendlyError } from '../errors/friendly';
import type { AiLogEntry } from '../ai/promptPack';
import type { Project, SoundRecipe } from '../project/types';
import type { Brief } from '../project/brief';
import type { Click } from '../project/pattern';
import type { Hand as HandAction } from '../serial/link';
import { hasNoSensors, type Sensor } from '../project/sensors';
import { Beat } from './Beat';
import { Box } from './Box';
import type { ChatDraft, CodeChatDraft, PatchDraft } from '../ai/chatDraft';
import type { MarkUsed } from '../ai/aiLog';
import { Code } from './Code';
import { Controls } from './Controls';
import type { Live } from './live';
import { LiveBox } from './LiveBox';
import { Sounds } from './Sounds';

export type Panel = 'play' | 'sounds' | 'beat' | 'controls' | 'code' | 'box';

export const PANELS: [Panel, string][] = [
  ['play', 'Play'], ['sounds', 'Sounds'], ['beat', 'Beat'], ['controls', 'Controls'], ['code', 'Code'], ['box', 'Box'],
];

export interface PanelViewProps {
  panel: Panel;
  project: Project;
  live: Live;
  boxPattern: number | null;       // the pattern the box says it is on; null until it says
  code: string;
  connected: boolean;
  realBox?: boolean;               // a real box is plugged in (not the virtual one)
  pluggedAddons: string[];
  sensors?: Sensor[] | null;       // built-in sensors the box reported; null when not known
  serial?: string | null;          // the serial number burned into the connected box; null when there is none
  boxNote: string;
  consoleText: string;
  error: (FriendlyError & { traceback: string }) | null;
  busy: string | null;
  aiLog: AiLogEntry[];
  aiDraft: CodeChatDraft;
  soundDraft: ChatDraft;
  canGoBack: boolean;
  onChange: (path: string, value: unknown) => void;
  /** One square clicked on the Beat page. */
  onClickStep: (click: Click) => void;
  onBrief: (brief: Brief) => void;
  onPlay: (name: string, where?: 'box' | 'here') => void;
  /** Play here while a button is held: a "hold" sound lets go when it comes up. */
  onHold?: (name: string, down: boolean) => void;
  onCode: (code: string) => void;
  onRun: () => void;
  onGoBack: () => void;
  onClearError: () => void;
  onLog: (entry: AiLogEntry) => void;
  onAiDraft: PatchDraft<CodeChatDraft>;
  onSoundDraft: PatchDraft<ChatDraft>;
  /** An answer from the team's AI chat was accepted: mark its AI log entry used. */
  onUsed: MarkUsed;
  onRecordOnBox: (name: string) => void;
  /** Ask the connected box for its project as it is now. Not set when there is no box, or it holds other work. */
  onBoxProject?: () => Promise<unknown>;
  onAddSound: (name: string, recipe: SoundRecipe) => void;
  onClip: (name: string, wav: Uint8Array) => void;
  onBeatTransport: (action: 'play' | 'stop') => void;
  onHand?: (hand: HandAction) => void;
  onExportProject: () => string | null;
  onImportProject: (text: string) => string | null;
  onExportAiLog: () => void;
  onClearAll: () => void;
  earned: number[];
  /** Load a starting point's project and code, after the team says yes. */
  onStartFrom: (id: string) => void;
}

export function PanelView(p: PanelViewProps) {
  const { project, onChange } = p;
  switch (p.panel) {
    case 'play':
      return <LiveBox
          project={project} live={p.live} connected={p.connected} realBox={p.realBox} sensors={p.sensors ?? null} onHand={p.onHand}
          onPad={(n) => project.pads[n] && p.onPlay(project.pads[n]!, 'here')}
        />;
    case 'sounds':
      return (
        <Sounds
          project={project} onChange={onChange} onPlay={p.onPlay} onHold={p.onHold} connected={p.connected} code={p.code}
          boxNote={p.boxNote} busy={p.busy} onBoxProject={p.onBoxProject}
          onRecordOnBox={hasNoSensors(p.sensors ?? null) ? undefined : p.onRecordOnBox} onAddSound={p.onAddSound}
          onClip={p.onClip} onLog={p.onLog} onUsed={p.onUsed} draft={p.soundDraft} onDraft={p.onSoundDraft}
          flash={p.live.flash}
        />
      );
    case 'beat':
      return (
        <Beat
          project={project} step={p.live.step} boxPattern={p.boxPattern} onChange={onChange} onClickStep={p.onClickStep}
          onTransport={p.onBeatTransport}
        />
      );
    case 'controls':
      return (
        <Controls
          project={project} onChange={onChange} onPlay={p.onPlay} pluggedAddons={p.pluggedAddons} connected={p.connected}
          sensors={p.sensors}
        />
      );
    case 'code':
      return (
        <Code
          project={project} sensors={p.sensors} code={p.code} onCode={p.onCode} onRun={p.onRun} busy={p.busy}
          connected={p.connected} consoleText={p.consoleText} error={p.error} onClearError={p.onClearError}
          log={p.aiLog} onLog={p.onLog} onUsed={p.onUsed} canGoBack={p.canGoBack} onGoBack={p.onGoBack}
          draft={p.aiDraft} onDraft={p.onAiDraft}
        />
      );
    case 'box':
      return (
        <Box
          project={project} aiCount={p.aiLog.length} onChange={onChange} onBrief={p.onBrief} onExport={p.onExportProject}
          onImport={p.onImportProject} onLoadCode={p.onCode} onExportAiLog={p.onExportAiLog} onClearAll={p.onClearAll} onLog={p.onLog}
          earned={p.earned} onStartFrom={p.onStartFrom} sensors={p.sensors} pluggedAddons={p.pluggedAddons} serial={p.serial}
        />
      );
  }
}
