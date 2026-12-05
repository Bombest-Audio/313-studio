import { useRef, useState } from 'preact/hooks';
import { MAX_SECONDS, prepareClip } from '../audio/wav';

type Stage = 'ready' | 'recording' | 'working';

/** Every channel of a decoded file, averaged into one. A stereo file keeps both sides instead of only the left. */
export function mixToMono(channels: Float32Array[]): Float32Array {
  if (channels.length === 0) return new Float32Array(0);
  if (channels.length === 1) return channels[0];
  const out = new Float32Array(channels[0].length);
  for (const channel of channels) for (let i = 0; i < out.length; i++) out[i] += (channel[i] ?? 0) / channels.length;
  return out;
}

/** A sound name from a file name: lowercase letters, numbers and _, starting with a letter. 21 characters at most, so
 *  the _2 to _99 that makes it unique still fits in 24. Nothing usable gives my_sound. */
export function soundNameFromFile(fileName: string): string {
  const name = fileName.replace(/\.[^.]*$/, '').toLowerCase().replace(/[^a-z0-9]+/g, '_').replace(/^[^a-z]+/, '')
    .slice(0, 21).replace(/_+$/, '');
  return name || 'my_sound';
}

export const FILE_HINT = `Only the first ${MAX_SECONDS} seconds are kept, after any silence at the start.`;
export const NOT_A_SOUND = 'That file is not a sound this Chromebook can play. Try an MP3 or WAV.';
export const SILENT_FILE = 'That file is silent. Try another one.';

/** Record from the Chromebook mic. Gives back a small WAV the box can play (audio/wav.ts). */
export function Recorder(props: {
  onClip: (wav: Uint8Array, name?: string) => void;    // name: a sound name from an added file
  onRecordOnBox?: () => void;      // set when a box with a mic is connected
  boxNote?: string;
  playsDry?: boolean;              // the effects box: say that its effects do not reach a recording
}) {
  const [stage, setStage] = useState<Stage>('ready');
  const [message, setMessage] = useState('');
  const picker = useRef<HTMLInputElement>(null);

  /** A sound file from this Chromebook: decoded, mixed to mono and made ready the same way as a recording. */
  async function addFile(file: File | undefined) {
    if (!file) return;
    setMessage('');
    setStage('working');
    let context: AudioContext | null = null;
    try {
      context = new AudioContext();
      let decoded: AudioBuffer;
      try {
        decoded = await context.decodeAudioData(await file.arrayBuffer());
      } catch {
        setMessage(NOT_A_SOUND);
        return;
      }
      const channels = Array.from({ length: decoded.numberOfChannels }, (_, i) => decoded.getChannelData(i));
      const wav = prepareClip(mixToMono(channels), decoded.sampleRate);
      if (wav.length <= 44) setMessage(SILENT_FILE);
      else {
        props.onClip(wav, soundNameFromFile(file.name));
        setMessage(`Added ${file.name}. ${FILE_HINT}`);
      }
    } catch (e) {
      setMessage(`Could not add that file: ${(e as Error).message}`);
    } finally {
      void context?.close().catch(() => undefined);
      if (picker.current) picker.current.value = '';       // the same file can be picked again
      setStage('ready');
    }
  }

  async function recordOnce() {
    setMessage('');
    try {
      const stream = await navigator.mediaDevices.getUserMedia({ audio: true });
      const recorder = new MediaRecorder(stream);
      const parts: Blob[] = [];
      recorder.ondataavailable = (e) => parts.push(e.data);
      const stopped = new Promise<void>((done) => (recorder.onstop = () => done()));
      recorder.start();
      setStage('recording');
      await new Promise((r) => setTimeout(r, 2000));
      recorder.stop();
      await stopped;
      stream.getTracks().forEach((t) => t.stop());
      setStage('working');
      const context = new AudioContext();
      const decoded = await context.decodeAudioData(await new Blob(parts).arrayBuffer());
      const wav = prepareClip(decoded.getChannelData(0), decoded.sampleRate);
      await context.close();
      if (wav.length <= 44) setMessage('That was too quiet. Try again, closer to the mic.');
      else props.onClip(wav);
    } catch (e) {
      const blocked = (e as Error).name === 'NotAllowedError';
      setMessage(
        blocked
          ? 'The mic is blocked. Allow it in the address bar, then try again.'
          : `Could not record: ${(e as Error).message}`,
      );
    } finally {
      setStage('ready');
    }
  }

  return (
    <div class="card" style={{ display: 'grid', gap: '8px' }}>
      <h2>Record or add a sound</h2>
      <p class="hint">
        Record 2 seconds from this Chromebook's mic, or add a sound file (MP3, WAV or M4A). Each one makes Save to box take a little longer.
      </p>
      {props.playsDry && <p class="hint">Recordings play dry on this box. Print one to hear your effects on it.</p>}
      <button class="btn primary" disabled={stage !== 'ready'} onClick={recordOnce}>
        {stage === 'recording' ? 'Recording...' : stage === 'working' ? 'Getting it ready...' : 'Record 2 seconds'}
      </button>
      <button class="btn" disabled={stage !== 'ready'} onClick={() => picker.current?.click()}>Add a sound file</button>
      <input ref={picker} type="file" accept="audio/*" hidden aria-label="Sound file"
        onChange={(e) => void addFile((e.target as HTMLInputElement).files?.[0])} />
      <span class="hint">{FILE_HINT}</span>
      {props.onRecordOnBox && (
        <button class="btn" disabled={stage !== 'ready'} onClick={props.onRecordOnBox}>Record on the box mic</button>
      )}
      {(message || props.boxNote) && <span class="hint" role="status">{message || props.boxNote}</span>}
    </div>
  );
}
