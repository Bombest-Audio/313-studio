// Sound files for the box: the Chromebook mic gives us audio, the box wants a small WAV (22,050 Hz mono 16-bit). That is
// the rate the box's own mixer runs at (firmware/CIRCUITPY/lib/box/audiobudget.py), and it refuses any other.
// Two seconds is about 88 KB. At 16 kHz, the old rate, it was 64 KB, so saving a recording takes about a third longer.
import type { SoundRecipe } from '../project/types';

export const BOX_RATE = 22050;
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

/** Change the sample rate. Going up, straight-line blending between neighbours is good enough for a drum hit or a voice.
 *  Going down, sounds too high for the new rate are taken out first, or they would come back as wrong, lower tones. */
export function resample(samples: Float32Array, fromRate: number, toRate: number): Float32Array {
  if (fromRate === toRate) return samples;
  const length = Math.floor((samples.length * toRate) / fromRate);
  const out = new Float32Array(length);
  const step = fromRate / toRate;
  for (let i = 0; i < length; i++) {
    const pos = i * step;
    if (step > 1) {
      out[i] = lowPassed(samples, pos, step);
      continue;
    }
    const a = Math.floor(pos);
    const b = Math.min(a + 1, samples.length - 1);
    out[i] = samples[a] + (samples[b] - samples[a]) * (pos - a);
  }
  return out;
}

const REACH = 10;                         // how far the low-pass looks each way, in samples at the new rate
const PASS = 0.92;                        // it starts a little under the highest tone the new rate can hold

/** The sound at one place, through a windowed-sinc low-pass for a rate `step` times lower. */
function lowPassed(samples: Float32Array, pos: number, step: number): number {
  const reach = REACH * step;
  let sum = 0, weights = 0;
  for (let j = Math.max(0, Math.ceil(pos - reach)); j <= Math.min(samples.length - 1, pos + reach); j++) {
    const x = (Math.PI * (j - pos) * PASS) / step;
    const weight = (x === 0 ? 1 : Math.sin(x) / x) * (0.5 + 0.5 * Math.cos((Math.PI * (j - pos)) / reach));
    sum += samples[j] * weight;
    weights += weight;
  }
  return sum / weights;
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

const SLOWEST = 4000;                     // a WAV that says it runs slower or faster than this is damaged
const FASTEST = 192_000;

/** The sound inside a plain PCM WAV (8 or 16-bit), mixed down to one channel. Null when it is anything else. */
export function decodeWav(wav: Uint8Array): { samples: Float32Array; rate: number; plain: boolean } | null {
  const view = new DataView(wav.buffer, wav.byteOffset, wav.byteLength);
  const tag = (at: number) => String.fromCharCode(...wav.subarray(at, at + 4));
  if (wav.length < 44 || tag(0) !== 'RIFF' || tag(8) !== 'WAVE') return null;
  let channels = 0, rate = 0, bits = 0;
  for (let at = 12; at + 8 <= wav.length;) {
    const size = view.getUint32(at + 4, true);
    const body = at + 8;
    if (tag(at) === 'fmt ' && body + 16 <= wav.length) {
      if (view.getUint16(body, true) !== 1) return null;                     // not plain PCM
      channels = view.getUint16(body + 2, true);
      rate = view.getUint32(body + 4, true);
      bits = view.getUint16(body + 14, true);
    } else if (tag(at) === 'data') {
      if (channels < 1 || rate < SLOWEST || rate > FASTEST || (bits !== 8 && bits !== 16)) return null;
      const bytes = bits / 8;
      const frames = Math.floor(Math.min(size, wav.length - body) / (bytes * channels));
      const samples = new Float32Array(frames);
      for (let i = 0; i < frames; i++) {
        let sum = 0;
        for (let c = 0; c < channels; c++) {
          const spot = body + (i * channels + c) * bytes;
          sum += bits === 16 ? view.getInt16(spot, true) / 32768 : (wav[spot] - 128) / 128;
        }
        samples[i] = sum / channels;
      }
      return { samples, rate, plain: channels === 1 && bits === 16 };
    }
    at = body + size + (size % 2);                                           // parts of a WAV start on even bytes
  }
  return null;
}

/** The biggest recording the app keeps or sends: the app itself makes 3 s at most, about 132 KB. */
export const MAX_CLIP_BYTES = 200_000;

/** A recording from a file or from storage, at the box's rate, or null when it is damaged or too big. The size after
 *  conversion is worked out first, so a damaged file can't make the page build a huge one. */
export function clipForBox(wav: Uint8Array): Uint8Array | null {
  if (wav.length <= 44 || wav.length > MAX_CLIP_BYTES) return null;
  const sound = decodeWav(wav);
  if (!sound || !sound.samples.length) return null;
  if (sound.plain && sound.rate === BOX_RATE) return wav;
  if (44 + 2 * Math.ceil((sound.samples.length * BOX_RATE) / sound.rate) > MAX_CLIP_BYTES) return null;
  return encodeWav(resample(sound.samples, sound.rate, BOX_RATE), BOX_RATE);
}

/** A WAV at the box's rate. One that already is comes back as the same object, and so does one we can't read. */
export function toBoxRate(wav: Uint8Array): Uint8Array {
  const sound = decodeWav(wav);
  if (!sound || (sound.plain && sound.rate === BOX_RATE)) return wav;
  return encodeWav(resample(sound.samples, sound.rate, BOX_RATE), BOX_RATE);
}

/** The same WAV, quieter. Volume 1 (or a WAV we can't read) comes back as the same object. */
export function bakeVolume(wav: Uint8Array, volume: number): Uint8Array {
  const level = Math.min(1, Math.max(0, volume));
  const sound = level === 1 ? null : decodeWav(wav);
  return sound ? encodeWav(sound.samples.map((s) => s * level), sound.rate) : wav;
}

/**
 * The recordings as they are written to a box. The box plays a recording as loud as its file is: it has no volume of
 * its own for one (play_clip in firmware/CIRCUITPY/lib/box/hw.py). So the sound's volume goes into the file here.
 * If two sounds share a recording, the louder one wins. Export and the virtual box use the recordings as they were made.
 */
export function clipsForBox(sounds: Record<string, Partial<SoundRecipe>>, clips: Record<string, Uint8Array>): Record<string, Uint8Array> {
  const volumes: Record<string, number> = {};
  for (const sound of Object.values(sounds)) {
    if (sound?.wave !== 'clip' || typeof sound.clip !== 'string') continue;
    const name = sound.clip.replace(/\.wav$/i, '');
    volumes[name] = Math.max(volumes[name] ?? 0, typeof sound.volume === 'number' ? sound.volume : 1);
  }
  return Object.fromEntries(Object.entries(clips).map(([name, wav]) => [name, bakeVolume(wav, volumes[name] ?? 1)]));
}

/** The files Save to box writes for the recordings, with their volume in them. */
export function clipFilesForBox(
  sounds: Record<string, Partial<SoundRecipe>>, clips: Record<string, Uint8Array>,
): { path: string; data: Uint8Array }[] {
  return Object.entries(clipsForBox(sounds, clips)).map(([name, data]) => ({ path: `/sounds/${name}.wav`, data }));
}
