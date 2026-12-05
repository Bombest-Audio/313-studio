// Which image goes on which board, where the page gets it, and the checks before any byte reaches a board.
// The images and their index.json come from firmware/cpfork/full_uf2.py and are kept in firmware/flash-images. The index
// is built into the page: it is the release this page trusts, for its own downloads and for any file the person picks.
// The build (scripts/flashImages.ts) refuses to finish unless both board images are there and match it.
import releaseIndex from '../../../firmware/flash-images/index.json';
import { RASPBERRY_PI_VID, RP2040_BOOT_PID, RP2350_BOOT_PID } from './picoboot';
import { FLASH_END, FLASH_SECTOR, PAGE, XIP_BASE, readUf2, sha256Hex } from './uf2';

export type Model = 'pico2' | 'pico2w';

/** The bootrom cannot tell a Pico 2 from a Pico 2 W, so the person picks. The Pico 2 runs the RP2350-Plus build:
 *  same chip, same pins for the box (docs/flashing.md, section 2). */
export const BOARD_FOR: Record<Model, string> = {
  pico2: 'waveshare_rp2350_plus',
  pico2w: 'raspberry_pi_pico2_w',
};

// Keep these drive offsets in sync with firmware/cpfork/full_uf2.py.
export const MAX_UF2_BYTES = (FLASH_END - XIP_BASE) * 2;
const DRIVE_OFFSET: Record<Model, number> = { pico2: 1024 * 1024, pico2w: 1540 * 1024 };

function imageName(name: string, board: string): boolean {
  return /^313box-[0-9a-f]{12}-cp[0-9.]+-[a-z0-9_]+-full\.uf2$/.test(name) && name.endsWith(`-${board}-full.uf2`);
}

/** The drive starts with a FAT boot sector, with no partition table: that is how CircuitPython formats it on the board,
 *  and how full_uf2.py builds it. `head` and `tail` are the two 256-byte pages of that 512-byte sector. */
function fatBootSector(head: Uint8Array | undefined, tail: Uint8Array | undefined): boolean {
  if (!head || !tail || head.length < 62 || tail.length < 256) return false;
  const first = new DataView(head.buffer, head.byteOffset, head.byteLength);
  const last = new DataView(tail.buffer, tail.byteOffset, tail.byteLength);
  const fsType = String.fromCharCode(...head.subarray(54, 57));
  return (head[0] === 0xeb || head[0] === 0xe9) && first.getUint16(11, true) === 512 && fsType === 'FAT' &&
    last.getUint16(254, true) === 0xaa55;
}

/** Verify that the file includes the firmware and the drive for the selected memory layout, protecting NVM. */
export function imagePages(bytes: Uint8Array, model: Model): Map<number, Uint8Array> {
  const pages = readUf2(bytes);
  const drive = XIP_BASE + DRIVE_OFFSET[model];
  if (!pages.has(XIP_BASE) || !fatBootSector(pages.get(drive), pages.get(drive + PAGE))) {
    throw new FileProblem('Pick the combined -full.uf2 image for this board. It must contain the firmware and drive files.');
  }
  for (const addr of pages.keys()) {
    if (addr >= drive - FLASH_SECTOR && addr < drive) {
      throw new FileProblem('This image would overwrite the board’s saved settings. Check the release and board model.');
    }
  }
  const last = Math.max(...pages.keys());
  if ((last + PAGE) % FLASH_SECTOR) throw new FileProblem('The drive image ends partway through a flash sector.');
  for (let addr = drive; addr <= last; addr += PAGE) {
    if (!pages.has(addr)) throw new FileProblem('The drive image is missing pages.');
  }
  return pages;
}

export interface FirmwareEntry {
  board: string;
  label: string;
  file: string;
  sha256: string;
  bytes: number;
  commit: string;
}

/** Check a release index: one entry per board, every field well formed, all from one commit. Throws if anything is off. */
export function parseIndex(raw: unknown): FirmwareEntry[] {
  const boards = (raw as { boards?: unknown } | null)?.boards;
  if (!Array.isArray(boards)) throw new Error('The firmware index has no boards list.');
  const entries = boards.map((value, n): FirmwareEntry => {
    const e = value as Partial<FirmwareEntry> | null;
    const ok = !!e && typeof e.board === 'string' && Object.values(BOARD_FOR).includes(e.board) &&
      typeof e.label === 'string' && typeof e.file === 'string' && imageName(e.file, e.board) &&
      typeof e.sha256 === 'string' && /^[0-9a-f]{64}$/.test(e.sha256) &&
      typeof e.bytes === 'number' && Number.isSafeInteger(e.bytes) && e.bytes > 0 && e.bytes <= MAX_UF2_BYTES && e.bytes % 512 === 0 &&
      typeof e.commit === 'string' && /^[0-9a-f]{40}$/.test(e.commit) && e.file.startsWith(`313box-${e.commit.slice(0, 12)}-`);
    if (!ok) throw new Error(`Firmware index entry ${n + 1} is malformed.`);
    return { board: e.board!, label: e.label!, file: e.file!, sha256: e.sha256!, bytes: e.bytes!, commit: e.commit! };
  });
  for (const board of Object.values(BOARD_FOR)) {
    const count = entries.filter((e) => e.board === board).length;
    if (count !== 1) throw new Error(`The firmware index must have exactly one image for ${board}, it has ${count}.`);
  }
  if (entries.length !== Object.values(BOARD_FOR).length) throw new Error('The firmware index lists a board this page does not know.');
  if (new Set(entries.map((e) => e.commit)).size !== 1) throw new Error('The firmware index mixes images from different commits.');
  return entries;
}

/** The release this page flashes, checked when the module loads. A bad index stops the build and the page. */
export const RELEASE: FirmwareEntry[] = parseIndex(releaseIndex);

export function entryFor(index: FirmwareEntry[], model: Model): FirmwareEntry | null {
  return index.find((e) => e.board === BOARD_FOR[model]) ?? null;
}

export class FileProblem extends Error {}

/** Download one image and check its size and sha256 against the index. */
export async function downloadImage(entry: FirmwareEntry, get: typeof fetch = fetch): Promise<Uint8Array> {
  let res: Response;
  try {
    res = await get(`firmware/${entry.file}`, { cache: 'no-store' });
  } catch {
    throw new FileProblem('The firmware file did not download. Check the Wi-Fi and press the button again.');
  }
  if (!res.ok) throw new FileProblem(`The firmware file is missing on this site (${res.status}).`);
  const bytes = new Uint8Array(await res.arrayBuffer());
  await checkImage(bytes, entry);
  return bytes;
}

export async function checkImage(bytes: Uint8Array, entry: Pick<FirmwareEntry, 'sha256' | 'bytes'>): Promise<void> {
  if (bytes.length !== entry.bytes) {
    throw new FileProblem(`The firmware file is ${bytes.length} bytes, not ${entry.bytes}. It is broken: download it again.`);
  }
  const got = await sha256Hex(bytes);
  if (got !== entry.sha256) throw new FileProblem('The firmware file does not match its checksum. It is broken: download it again.');
}

/** A file the person picked from their computer. It must be, byte for byte, the release image for the chosen board.
 *  A file that only looks right (good name, readable UF2) can still be cut short or hold the wrong drive, so the name
 *  and the file's own structure are never enough. The release checksums are built into the page, so this works with
 *  no Wi-Fi too. Returns the file's sha256. */
export async function checkPickedFile(name: string, bytes: Uint8Array, model: Model, release: FirmwareEntry[] = RELEASE): Promise<string> {
  if (!name.endsWith('.uf2')) throw new FileProblem('Pick the .uf2 file from the release.');
  const sha = await sha256Hex(bytes);
  const entry = release.find((e) => e.board === BOARD_FOR[model]);
  if (entry && entry.sha256 === sha && entry.bytes === bytes.length) return sha;
  const other = release.find((e) => e.sha256 === sha && e.bytes === bytes.length);
  if (other) throw new FileProblem(`This file is for a ${other.label}, not a ${model === 'pico2w' ? 'Pico 2 W' : 'Pico 2'}. Pick the other file.`);
  const code = release[0]?.commit.slice(0, 12) ?? '';
  throw new FileProblem(`This file is not the release file for this board. Use the file with "${BOARD_FOR[model]}" from release ${code}.`);
}

export type DeviceKind = 'rp2350-boot' | 'rp2040-boot' | 'other';

export function deviceKind(device: Pick<USBDevice, 'vendorId' | 'productId'>): DeviceKind {
  if (device.vendorId !== RASPBERRY_PI_VID) return 'other';
  if (device.productId === RP2350_BOOT_PID) return 'rp2350-boot';
  if (device.productId === RP2040_BOOT_PID) return 'rp2040-boot';
  return 'other';
}
