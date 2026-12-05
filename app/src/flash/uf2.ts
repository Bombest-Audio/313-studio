// Reading a UF2 file into what PICOBOOT writes: flash ranges, whole 4 KiB sectors. Pure functions, tested in
// test/flash.test.ts. The combined UF2s come from firmware/cpfork/full_uf2.py.
export const UF2_BLOCK = 512;
export const PAGE = 256;
export const FLASH_SECTOR = 4096;
export const XIP_BASE = 0x10000000;
export const FLASH_END = XIP_BASE + 4 * 1024 * 1024;   // both supported board builds use 4 MiB
export const RP2350_ARM_S = 0xe48bff59;
const MAGIC0 = 0x0a324655;
const MAGIC1 = 0x9e5d5157;
const MAGIC_END = 0x0ab16f30;
const FAMILY_PRESENT = 0x2000;
const NOT_MAIN_FLASH = 0x1;

/** One run of flash to write: a start address and its bytes. Always starts and ends on a 4 KiB sector boundary. */
export interface FlashRange {
  addr: number;
  data: Uint8Array;
}

export class Uf2Error extends Error {}

/** The pages of a UF2, by flash address. Throws Uf2Error when the file is not an RP2350 flash image. */
export function readUf2(bytes: Uint8Array): Map<number, Uint8Array> {
  if (bytes.length === 0 || bytes.length > (FLASH_END - XIP_BASE) * 2 || bytes.length % UF2_BLOCK) throw new Uf2Error('This is not a UF2 file.');
  const view = new DataView(bytes.buffer, bytes.byteOffset, bytes.byteLength);
  const pages = new Map<number, Uint8Array>();
  const blocks = new Set<number>();
  const count = bytes.length / UF2_BLOCK;
  for (let at = 0; at < bytes.length; at += UF2_BLOCK) {
    const u32 = (o: number) => view.getUint32(at + o, true);
    if (u32(0) !== MAGIC0 || u32(4) !== MAGIC1 || u32(508) !== MAGIC_END) throw new Uf2Error('This is not a UF2 file.');
    const flags = u32(8), addr = u32(12), size = u32(16), family = u32(28);
    const number = u32(20);
    if (u32(24) !== count || number >= count || blocks.has(number)) {
      throw new Uf2Error('This UF2 is incomplete or has duplicate block numbers.');
    }
    blocks.add(number);
    if (flags & NOT_MAIN_FLASH) throw new Uf2Error('This UF2 contains blocks that do not write to main flash.');
    if (!(flags & FAMILY_PRESENT) || family !== RP2350_ARM_S) {
      throw new Uf2Error('This UF2 is not for an RP2350 board.');
    }
    if (size !== PAGE || addr % PAGE || addr < XIP_BASE || addr + PAGE > FLASH_END) {
      throw new Uf2Error('This UF2 writes outside the flash chip.');
    }
    if (pages.has(addr)) throw new Uf2Error('This UF2 writes the same place twice.');
    pages.set(addr, bytes.slice(at + 32, at + 32 + PAGE));
  }
  if (!pages.size) throw new Uf2Error('This UF2 is empty.');
  return pages;
}

/** Whole sectors to erase and write, joined into runs. A page the UF2 leaves out of a sector it touches is written
 *  as 0xFF, which is what the bootrom's own UF2 copy leaves there after its erase. */
export function flashRanges(pages: Map<number, Uint8Array>): FlashRange[] {
  const sectors = [...new Set([...pages.keys()].map((a) => a - (a % FLASH_SECTOR)))].sort((a, b) => a - b);
  const runs: number[][] = [];
  for (const s of sectors) {
    const last = runs[runs.length - 1];
    if (last && last[last.length - 1] + FLASH_SECTOR === s) last.push(s);
    else runs.push([s]);
  }
  return runs.map((run) => {
    const addr = run[0];
    const data = new Uint8Array(run.length * FLASH_SECTOR).fill(0xff);
    for (let a = addr; a < addr + data.length; a += PAGE) {
      const page = pages.get(a);
      if (page) data.set(page, a - addr);
    }
    return { addr, data };
  });
}

export function totalBytes(ranges: FlashRange[]): number {
  return ranges.reduce((n, r) => n + r.data.length, 0);
}

export async function sha256Hex(bytes: Uint8Array): Promise<string> {
  const digest = await crypto.subtle.digest('SHA-256', bytes as Uint8Array<ArrayBuffer>);
  return [...new Uint8Array(digest)].map((b) => b.toString(16).padStart(2, '0')).join('');
}
