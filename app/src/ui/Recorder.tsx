import { useState } from 'preact/hooks';
import { BOX_RATE, prepareClip } from '../audio/wav';

type Stage = 'ready' | 'recording' | 'working';

/** Record from the Chromebook mic. Gives back a small WAV the box can play (16 kHz mono). */
export function Recorder(props: {
  onClip: (wav: Uint8Array) => void;
  onRecordOnBox?: () => void;      // set when a real box is connected
  boxNote?: string;
  keepNote?: string;               // set when recordings will not survive a reload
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
        Records 2 seconds from this Chromebook's mic. Clap, speak or tap the desk. ({BOX_RATE / 1000} kHz, saved on the box.)
      </p>
      <button class="btn primary" disabled={stage !== 'ready'} onClick={recordOnce}>
        {stage === 'recording' ? 'Recording...' : stage === 'working' ? 'Getting it ready...' : 'Record 2 seconds'}
      </button>
      {props.onRecordOnBox && (
        <button class="btn" disabled={stage !== 'ready'} onClick={props.onRecordOnBox}>Record on the box mic</button>
      )}
      {(message || props.boxNote) && <span class="hint" role="status">{message || props.boxNote}</span>}
      {props.keepNote && <span class="hint" role="alert">{props.keepNote}</span>}
    </div>
  );
}
