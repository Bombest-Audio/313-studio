// Saving files to the box through CircuitPython's raw REPL (the method Adafruit's browser editor uses).
// Flow: Ctrl-C stops the engine -> any key enters the REPL -> Ctrl-A raw mode -> send code + Ctrl-D, read
// "OK<output>\x04<error>\x04>" -> repeat -> Ctrl-B leaves raw mode -> Ctrl-D soft-reboots into the engine.
// boot.py hid the USB drive and remounted the filesystem writable, which is what lets open(..., "wb") work.
import type { Transport } from './connection';

export const CTRL_A = '\x01';
export const CTRL_B = '\x02';
export const CTRL_C = '\x03';
export const CTRL_D = '\x04';

export interface BoxFile {
  path: string;            // absolute on the box, e.g. "/project.json"
  data: Uint8Array | string;
}

const enc = new TextEncoder();

export function toBytes(data: Uint8Array | string): Uint8Array {
  return typeof data === 'string' ? enc.encode(data) : data;
}

// Each exec line must stay short enough for the raw REPL's input buffer, so files go over in small base64 pieces.
const CHUNK_BYTES = 384;
const SETTLE_MS = 4000;     // the box may still be stopping team code
const PROMPT_MS = 3000;

export function base64Chunks(bytes: Uint8Array, chunkBytes = CHUNK_BYTES): string[] {
  const out: string[] = [];
  for (let i = 0; i < bytes.length; i += chunkBytes) {
    let bin = '';
    for (const b of bytes.subarray(i, i + chunkBytes)) bin += String.fromCharCode(b);
    out.push(btoa(bin));
  }
  return out;
}

/** "/sounds/kick.wav" -> ["/sounds"]; "/a/b/c.txt" -> ["/a", "/a/b"]; "/project.json" -> []. */
export function parentFolders(path: string): string[] {
  const parts = path.split('/').filter(Boolean).slice(0, -1);
  return parts.map((_, i) => '/' + parts.slice(0, i + 1).join('/'));
}

/** Python snippets that write one file, each small enough for a single raw-REPL exec.
 *  Writes to path + ".tmp", checks the size, then swaps it in, so a pulled cable never leaves half a file. */
export function writeFileScripts(file: BoxFile, chunksPerExec = 8): string[] {
  const bytes = toBytes(file.data);
  const tmp = file.path + '.tmp';
  const chunks = base64Chunks(bytes);
  const folders = parentFolders(file.path)
    .map((dir) => `try:\n    os.mkdir(${JSON.stringify(dir)})\nexcept OSError:\n    pass`)
    .join('\n');
  const scripts = [`import os, binascii\n${folders ? folders + '\n' : ''}_f = open(${JSON.stringify(tmp)}, "wb")`];
  for (let i = 0; i < chunks.length; i += chunksPerExec) {
    scripts.push(chunks.slice(i, i + chunksPerExec).map((c) => `_f.write(binascii.a2b_base64("${c}"))`).join('\n'));
  }
  scripts.push(
    [
      '_f.close()',
      `_n = os.stat(${JSON.stringify(tmp)})[6]`,
      `assert _n == ${bytes.length}, "size mismatch %d" % _n`,
      'try:',
      `    os.remove(${JSON.stringify(file.path)})`,
      'except OSError:',
      '    pass',
      `os.rename(${JSON.stringify(tmp)}, ${JSON.stringify(file.path)})`,
      'print("saved", _n)',
    ].join('\n'),
  );
  return scripts;
}

/** Split a raw-REPL reply "OK<stdout>\x04<stderr>\x04>" into its parts. */
export function parseRawReply(text: string): { ok: boolean; out: string; err: string } {
  const start = text.indexOf('OK');
  if (start < 0) return { ok: false, out: '', err: text };
  const rest = text.slice(start + 2);
  const [out = '', err = ''] = rest.split(CTRL_D);
  return { ok: err.trim() === '', out, err };
}

export async function enterRawRepl(t: Transport) {
  t.mark();
  await t.write(CTRL_C + CTRL_C);
  // CircuitPython: "Press any key to enter the REPL" after code stops; or straight to ">>>" if already there.
  await t.waitFor(/Press any key|>>> ?$/m, SETTLE_MS).catch(() => undefined);
  t.mark();
  await t.write('\r');
  await t.waitFor('>>>', PROMPT_MS);
  t.mark();
  await t.write(CTRL_A);
  await t.waitFor('raw REPL; CTRL-B to exit', PROMPT_MS);
}

export async function execRaw(t: Transport, code: string, timeoutMs = 5000) {
  t.mark();
  await t.write(code + CTRL_D);
  const reply = await t.waitFor(new RegExp(`OK[\\s\\S]*${CTRL_D}[\\s\\S]*${CTRL_D}>`), timeoutMs);
  const result = parseRawReply(reply);
  if (!result.ok) throw new Error(result.err.trim() || 'the box refused the code');
  return result.out;
}

/** Write files and restart the engine. onProgress gets 0..1. */
export async function saveFiles(t: Transport & { quiet: boolean }, files: BoxFile[], onProgress?: (f: number) => void) {
  const scripts = files.flatMap((f) => writeFileScripts(f));
  t.quiet = true;
  try {
    await enterRawRepl(t);
    for (let i = 0; i < scripts.length; i++) {
      await execRaw(t, scripts[i]);
      onProgress?.((i + 1) / scripts.length);
    }
  } finally {
    // Parse live messages again before reboot so a startup error can reach the app.
    try {
      await t.write(CTRL_B);
    } finally {
      t.quiet = false;
    }
    await t.write(CTRL_D); // Soft reboot loads the saved files and starts the engine again.
  }
}
