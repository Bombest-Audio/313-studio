// Recording a sound: the Chromebook mic gives us audio, the box wants a small WAV (16 kHz mono 16-bit, docs/project-format.md).
export const BOX_RATE = 16000;
export const MAX_SECONDS = 2;

/** Cut quiet audio from the start and the end, keeping a small cushion so the sound does not click. */
export function trimSilence(samples: Float32Array, threshold = 0.02, cushion = 160): Float32Array {
  let first = 0;
  while (first < samples.length && Math.abs(samples[first]) < threshold) first++;
  if (first === samples.length) return new Float32Array(0);
  let last = samples.length - 1;
  while (last > first && Math.abs(samples[last]) < threshold) last--;
  return samples.slice(Math.max(0, first - cushion), Math.min(samples.length, last + 1 + cushion));
}

/** Change the sample rate with straight-line blending between neighbours. Good enough for a drum hit or a voice. */
export function resample(samples: Float32Array, fromRate: number, toRate: number): Float32Array {
  if (fromRate === toRate) return samples;
  const length = Math.floor((samples.length * toRate) / fromRate);
  const out = new Float32Array(length);
  const step = fromRate / toRate;
  for (let i = 0; i < length; i++) {
    const pos = i * step;
    const a = Math.floor(pos);
    const b = Math.min(a + 1, samples.length - 1);
    out[i] = samples[a] + (samples[b] - samples[a]) * (pos - a);
  }
  return out;
}

/** Scale so the loudest part reaches 0.9 of full volume, so quiet recordings are still easy to hear. */
export function normalise(samples: Float32Array): Float32Array {
  let peak = 0;
  for (const s of samples) peak = Math.max(peak, Math.abs(s));
  if (peak === 0) return samples;
  const gain = 0.9 / peak;
  return samples.map((s) => s * gain);
}

/** Write a mono 16-bit WAV file. */
export function encodeWav(samples: Float32Array, rate = BOX_RATE): Uint8Array {
  const bytes = new Uint8Array(44 + samples.length * 2);
  const view = new DataView(bytes.buffer);
  const text = (at: number, s: string) => [...s].forEach((c, i) => view.setUint8(at + i, c.charCodeAt(0)));
  text(0, 'RIFF');
  view.setUint32(4, 36 + samples.length * 2, true);
  text(8, 'WAVE');
  text(12, 'fmt ');
  view.setUint32(16, 16, true);
  view.setUint16(20, 1, true);              // plain PCM
  view.setUint16(22, 1, true);              // one channel
  view.setUint32(24, rate, true);
  view.setUint32(28, rate * 2, true);       // bytes per second
  view.setUint16(32, 2, true);              // bytes per sample frame
  view.setUint16(34, 16, true);
  text(36, 'data');
  view.setUint32(40, samples.length * 2, true);
  samples.forEach((s, i) => {
    const clipped = Math.max(-1, Math.min(1, s));
    view.setInt16(44 + i * 2, clipped < 0 ? clipped * 32768 : clipped * 32767, true);
  });
  return bytes;
}

/** Everything between the mic and the file: trim, resample, cap the length, level out, encode. */
export function prepareClip(samples: Float32Array, fromRate: number): Uint8Array {
  const trimmed = trimSilence(samples);
  const small = resample(trimmed, fromRate, BOX_RATE).slice(0, BOX_RATE * MAX_SECONDS);
  return encodeWav(normalise(small), BOX_RATE);
}
