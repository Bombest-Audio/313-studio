// The whole flash of one board over PICOBOOT: take the board for this page, erase, write, read back, restart.
// Progress is reported as one number 0..1 across all of it, plus the step it is in.
import { Picoboot, EXCLUSIVE } from './picoboot';
import { FLASH_SECTOR, totalBytes, type FlashRange } from './uf2';

export type FlashStep = 'erase' | 'write' | 'verify' | 'restart';

const ERASE_CHUNK = 16 * FLASH_SECTOR;   // 64 KiB per erase command: fine-grained enough for the progress bar
const WRITE_CHUNK = FLASH_SECTOR;
const READ_CHUNK = FLASH_SECTOR;
// How long each part takes, roughly, measured on 313-001: erasing is quick, writing is slow, reading is quick.
const WEIGHT: Record<Exclude<FlashStep, 'restart'>, number> = { erase: 0.15, write: 0.6, verify: 0.25 };

export class VerifyError extends Error {
  constructor(readonly addr: number) {
    super(`The board read back different bytes at 0x${addr.toString(16)}.`);
  }
}

export interface Progress {
  (step: FlashStep, fraction: number): void;
}

/** Erase, write and check every range, then restart the board into the new firmware. */
export async function flashRanges(boot: Picoboot, ranges: FlashRange[], onProgress: Progress): Promise<void> {
  const total = totalBytes(ranges);
  let base = 0;
  const report = (step: Exclude<FlashStep, 'restart'>, done: number) => {
    onProgress(step, Math.min(1, base + WEIGHT[step] * (done / total)));
  };
  await boot.exclusive(EXCLUSIVE);
  await boot.exitXip();

  let done = 0;
  report('erase', 0);
  for (const r of ranges) {
    for (let at = 0; at < r.data.length; at += ERASE_CHUNK) {
      const size = Math.min(ERASE_CHUNK, r.data.length - at);
      await boot.erase(r.addr + at, size);
      done += size;
      report('erase', done);
    }
  }
  base += WEIGHT.erase;

  done = 0;
  for (const r of ranges) {
    for (let at = 0; at < r.data.length; at += WRITE_CHUNK) {
      const chunk = r.data.subarray(at, at + WRITE_CHUNK);
      await boot.write(r.addr + at, chunk);
      done += chunk.length;
      report('write', done);
    }
  }
  base += WEIGHT.write;

  done = 0;
  for (const r of ranges) {
    for (let at = 0; at < r.data.length; at += READ_CHUNK) {
      const want = r.data.subarray(at, at + READ_CHUNK);
      const got = await boot.read(r.addr + at, want.length);
      for (let i = 0; i < want.length; i++) {
        if (got[i] !== want[i]) throw new VerifyError(r.addr + at + i);
      }
      done += want.length;
      report('verify', done);
    }
  }
  onProgress('restart', 1);
  await boot.reboot();
}
