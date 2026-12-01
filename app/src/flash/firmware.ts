// Which image goes on which board, where the page gets it, and the checks before any byte reaches a board.
// The images and firmware/index.json come from firmware/cpfork/full_uf2.py, copied into public/firmware at deploy.
import { RASPBERRY_PI_VID, RP2040_BOOT_PID, RP2350_BOOT_PID } from './picoboot';
import { sha256Hex } from './uf2';

export type Model = 'pico2' | 'pico2w';

/** The bootrom cannot tell a Pico 2 from a Pico 2 W, so the person picks. The Pico 2 runs the RP2350-Plus build:
 *  same chip, same pins for the box (docs/flashing.md, section 2). */
export const BOARD_FOR: Record<Model, string> = {
  pico2: 'waveshare_rp2350_plus',
  pico2w: 'raspberry_pi_pico2_w',
};

export interface FirmwareEntry {
  board: string;
  label: string;
  file: string;
  sha256: string;
  bytes: number;
  commit: string;
}

export const INDEX_URL = 'firmware/index.json';

/** The images this site serves, or null when it serves none (then the person picks a file). */
export async function loadIndex(get: typeof fetch = fetch): Promise<FirmwareEntry[] | null> {
  try {
    const res = await get(INDEX_URL, { cache: 'no-store' });
    if (!res.ok) return null;
    const index = (await res.json()) as { boards?: FirmwareEntry[] };
    return Array.isArray(index.boards) && index.boards.length ? index.boards : null;
  } catch {
    return null;
  }
}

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

/** A file the person picked from their computer: it must be the image for the chosen board. When the site has an
 *  index, the file must also be one of its images, byte for byte. */
export async function checkPickedFile(name: string, bytes: Uint8Array, model: Model, index: FirmwareEntry[] | null): Promise<string> {
  const board = BOARD_FOR[model];
  if (!name.endsWith('.uf2')) throw new FileProblem('Pick the .uf2 file from the release.');
  if (!name.includes(`-${board}`)) {
    throw new FileProblem(`This file is not for a ${model === 'pico2w' ? 'Pico 2 W' : 'Pico 2'}. Pick the file with "${board}" in its name.`);
  }
  const sha = await sha256Hex(bytes);
  if (index) {
    const entry = index.find((e) => e.board === board);
    if (entry && entry.sha256 !== sha) throw new FileProblem('This file is not the one this site has for this board. Use the site\'s file, or check the release.');
  }
  return sha;
}

export type DeviceKind = 'rp2350-boot' | 'rp2040-boot' | 'other';

export function deviceKind(device: Pick<USBDevice, 'vendorId' | 'productId'>): DeviceKind {
  if (device.vendorId !== RASPBERRY_PI_VID) return 'other';
  if (device.productId === RP2350_BOOT_PID) return 'rp2350-boot';
  if (device.productId === RP2040_BOOT_PID) return 'rp2040-boot';
  return 'other';
}
