import { useState } from 'preact/hooks';
import { prepareClip } from '../audio/wav';

type Stage = 'ready' | 'recording' | 'working';

/** Record from the Chromebook mic. Gives back a small WAV the box can play (audio/wav.ts). */
export function Recorder(props: {
  onClip: (wav: Uint8Array) => void;
  onRecordOnBox?: () => void;      // set when a box with a mic is connected
  boxNote?: string;
  playsDry?: boolean;              // the effects box: say that its effects do not reach a recording
}) {
  const [stage, setStage] = useState<Stage>('ready');
  const [message, setMessage] = useState('');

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
      <h2>Record a sound</h2>
      <p class="hint">
        Records 2 seconds from this Chromebook's mic. Clap, speak or tap the desk. Each recording makes Save to box take a little longer.
      </p>
      {props.playsDry && <p class="hint">Recordings play dry on this box. Print one to hear your effects on it.</p>}
      <button class="btn primary" disabled={stage !== 'ready'} onClick={recordOnce}>
        {stage === 'recording' ? 'Recording...' : stage === 'working' ? 'Getting it ready...' : 'Record 2 seconds'}
      </button>
      {props.onRecordOnBox && (
        <button class="btn" disabled={stage !== 'ready'} onClick={props.onRecordOnBox}>Record on the box mic</button>
      )}
      {(message || props.boxNote) && <span class="hint" role="status">{message || props.boxNote}</span>}
    </div>
  );
}
