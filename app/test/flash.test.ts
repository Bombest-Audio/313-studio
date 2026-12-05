// The flash page's parts without a board: UF2 reading, the PICOBOOT packets, a whole flash against a pretend RP2350
// bootrom that keeps a flash chip in memory, and the file checks.
import { describe, expect, it, vi } from 'vitest';
import { checkBootDrive } from '../src/flash/bootDrive';
import { parseFacts } from '../src/flash/boxSerial';
import { flashRanges as flashBoard, VerifyError } from '../src/flash/flash';
import { readFileSync } from 'node:fs';
import { checkFlashImages } from '../scripts/flashImages';
import {
  BOARD_FOR, checkImage, checkPickedFile, deviceKind, downloadImage, entryFor, FileProblem, imagePages, parseIndex, RELEASE, type FirmwareEntry,
} from '../src/flash/firmware';
import { commandPacket, findInterface, Picoboot, PICOBOOT_MAGIC, PicobootError, type PicobootDevice } from '../src/flash/picoboot';
import { flashRanges, readUf2, sha256Hex, totalBytes, Uf2Error } from '../src/flash/uf2';

const BASE = 0x10000000;

function uf2(pages: [number, number][], family = 0xe48bff59): Uint8Array {
  const out = new Uint8Array(pages.length * 512);
  const view = new DataView(out.buffer);
  pages.forEach(([addr, fill], n) => {
    const at = n * 512;
    view.setUint32(at, 0x0a324655, true);
    view.setUint32(at + 4, 0x9e5d5157, true);
    view.setUint32(at + 8, 0x2000, true);
    view.setUint32(at + 12, addr, true);
    view.setUint32(at + 16, 256, true);
    view.setUint32(at + 20, n, true);
    view.setUint32(at + 24, pages.length, true);
    view.setUint32(at + 28, family, true);
    out.fill(fill, at + 32, at + 32 + 256);
    view.setUint32(at + 508, 0x0ab16f30, true);
  });
  return out;
}

/** A combined image as full_uf2.py lays it out: the drive starts with a FAT boot sector and no partition table.
 *  `mbr` makes the old, wrong layout (a partition table, the volume at sector 63) that the board refused. */
function combinedImage(drive: number, extra: [number, number][] = [], skip = -1, mbr = false): Uint8Array {
  const pages: [number, number][] = [[BASE, 1], ...extra];
  for (let offset = 0; offset < 4096; offset += 256) {
    if (offset !== skip) pages.push([BASE + drive + offset, 0]);
  }
  const bytes = uf2(pages);
  const at = (addr: number) => (pages.findIndex(([a]) => a === addr) * 512) + 32;
  const view = new DataView(bytes.buffer);
  const head = at(BASE + drive);
  const tail = at(BASE + drive + 256);
  if (mbr) {
    view.setUint32(tail + 198, 63, true);
  } else if (head >= 32) {
    bytes.set([0xeb, 0xfe, 0x90], head);
    view.setUint16(head + 11, 512, true);
    bytes.set([...'FAT     '].map((c) => c.charCodeAt(0)), head + 54);
  }
  if (tail >= 32) view.setUint16(tail + 254, 0xaa55, true);
  return bytes;
}

/** A pretend RP2350 in BOOTSEL: parses PICOBOOT packets the way the bootrom does and keeps 4 MiB of flash. */
class PretendBoard implements PicobootDevice {
  flash = new Uint8Array(4 * 1024 * 1024).fill(0x5a);
  log: string[] = [];
  opened = false;
  claimed = -1;
  badRead = -1;                 // an address that reads back wrong
  rebootFails = false;
  failWriteAt = -1;             // a write command that stalls
  private pending: { id: number; addr: number; size: number; length: number } | null = null;
  private awaitingAck: 'in' | 'out' | null = null;
  private readOut: Uint8Array | null = null;
  configuration = {
    interfaces: [
      { interfaceNumber: 0, claimed: false, alternate: { interfaceClass: 8, interfaceSubclass: 6, interfaceProtocol: 80, endpoints: [] } },
      {
        interfaceNumber: 1, claimed: false,
        alternate: {
          interfaceClass: 0xff, interfaceSubclass: 0, interfaceProtocol: 0,
          endpoints: [{ endpointNumber: 3, direction: 'out' as const, type: 'bulk' as const }, { endpointNumber: 4, direction: 'in' as const, type: 'bulk' as const }],
        },
      },
    ],
  };

  async open() { this.opened = true; }
  async close() { this.opened = false; }
  async selectConfiguration() {}
  async claimInterface(n: number) { this.claimed = n; }
  async releaseInterface() { this.claimed = -1; }
  async clearHalt() {}
  async controlTransferOut(setup: USBControlTransferParameters) {
    this.log.push(`control ${setup.request.toString(16)}`);
    this.pending = null;
    this.awaitingAck = null;
    return { bytesWritten: 0, status: 'ok' as const };
  }
  async controlTransferIn() {
    const data = new DataView(new ArrayBuffer(16));
    data.setUint32(4, 5, true);
    return { data, status: 'ok' as const };
  }

  private offset(addr: number) {
    return addr - BASE;
  }

  async transferOut(ep: number, raw: BufferSource) {
    expect(ep).toBe(3);
    const data = new Uint8Array(raw as ArrayBuffer);
    if (this.awaitingAck === 'out') {
      expect(data.length).toBe(0);
      this.awaitingAck = null;
      return { bytesWritten: 0, status: 'ok' as const };
    }
    if (this.pending) {                               // the data of a write
      const { addr, length } = this.pending;
      expect(data.length).toBe(length);
      if (addr === this.failWriteAt) return { bytesWritten: 0, status: 'stall' as const };
      const at = this.offset(addr);
      for (let i = 0; i < data.length; i++) {
        expect(this.flash[at + i]).toBe(0xff);          // a write never lands on unerased flash
        this.flash[at + i] = data[i];
      }
      this.pending = null;
      this.awaitingAck = 'in';
      return { bytesWritten: data.length, status: 'ok' as const };
    }
    expect(data.length).toBe(32);
    const view = new DataView(data.buffer, data.byteOffset);
    expect(view.getUint32(0, true)).toBe(PICOBOOT_MAGIC);
    const id = data[8], size = data[9], length = view.getUint32(12, true);
    const a = view.getUint32(16, true), b = view.getUint32(20, true);
    const name = { 0x01: 'exclusive', 0x03: 'erase', 0x84: 'read', 0x05: 'write', 0x06: 'exit_xip', 0x0a: 'reboot2' }[id] ?? `cmd ${id}`;
    this.log.push(name === 'exclusive' ? `exclusive ${data[16]}` : name === 'reboot2' ? `reboot2 ${a} ${b}` : ['erase', 'read', 'write'].includes(name) ? `${name} ${a.toString(16)} ${b}` : name);
    if (id === 0x0a && this.rebootFails) return { bytesWritten: 0, status: 'stall' as const };
    if (id === 0x03) {
      expect(size).toBe(8);
      expect(a % 4096).toBe(0);
      expect(b % 4096).toBe(0);
      this.flash.fill(0xff, this.offset(a), this.offset(a) + b);
      this.awaitingAck = 'in';
    } else if (id === 0x05) {
      expect(b).toBe(length);
      expect(a % 256).toBe(0);
      this.pending = { id, addr: a, size: b, length };
    } else if (id === 0x84) {
      this.readOut = this.flash.slice(this.offset(a), this.offset(a) + b);
      if (this.badRead >= a && this.badRead < a + b) this.readOut[this.badRead - a] ^= 1;
    } else {
      this.awaitingAck = 'in';
    }
    return { bytesWritten: 32, status: 'ok' as const };
  }

  async transferIn(ep: number, length: number) {
    expect(ep).toBe(4);
    if (this.readOut) {
      expect(length).toBe(this.readOut.length);
      const out = this.readOut;
      this.readOut = null;
      this.awaitingAck = 'out';
      return { data: new DataView(out.buffer), status: 'ok' as const };
    }
    expect(this.awaitingAck).toBe('in');
    this.awaitingAck = null;
    return { data: new DataView(new ArrayBuffer(0)), status: 'ok' as const };
  }
}

describe('UF2', () => {
  it('reads pages and makes whole erased sectors, joined into runs', () => {
    const file = uf2([[BASE, 1], [BASE + 256, 2], [BASE + 4096, 3], [BASE + 0x100000, 4]]);
    const ranges = flashRanges(readUf2(file));
    expect(ranges.map((r) => [r.addr, r.data.length])).toEqual([[BASE, 8192], [BASE + 0x100000, 4096]]);
    expect(ranges[0].data[0]).toBe(1);
    expect(ranges[0].data[256]).toBe(2);
    expect(ranges[0].data[512]).toBe(0xff);
    expect(ranges[0].data[4096]).toBe(3);
    expect(totalBytes(ranges)).toBe(12288);
  });

  it('checks the selected drive layout and refuses missing or protected pages', () => {
    const plus = 1024 * 1024;
    const wireless = 1540 * 1024;
    expect(imagePages(combinedImage(plus), 'pico2').has(BASE + plus)).toBe(true);
    expect(imagePages(combinedImage(wireless), 'pico2w').has(BASE + wireless)).toBe(true);
    expect(() => imagePages(combinedImage(wireless), 'pico2')).toThrow(/combined/);
    // The old layout with a partition table: the board reformatted it, so the page must refuse it
    expect(() => imagePages(combinedImage(plus, [], -1, true), 'pico2')).toThrow(/combined/);
    expect(() => imagePages(uf2([[BASE, 1]]), 'pico2')).toThrow(/combined/);
    expect(() => imagePages(combinedImage(plus, [[BASE + plus - 4096, 1]]), 'pico2')).toThrow(/saved settings/);
    expect(() => imagePages(combinedImage(plus, [], 512), 'pico2')).toThrow(/missing pages/);
  });

  it('refuses a truncated UF2 before it can produce flash ranges', () => {
    const file = uf2([[BASE, 1], [BASE + 256, 2]]);
    expect(() => readUf2(file.slice(0, 512))).toThrow(/incomplete/);
    expect(() => readUf2(uf2([[BASE + 4 * 1024 * 1024, 1]]))).toThrow(/outside the flash/);
  });

  it('refuses files that are not RP2350 flash images', () => {
    expect(() => readUf2(new Uint8Array(0))).toThrow(Uf2Error);
    expect(() => readUf2(new Uint8Array(512))).toThrow(Uf2Error);
    expect(() => readUf2(uf2([[BASE, 1]], 0xe48bff56))).toThrow(/not for an RP2350/);
    expect(() => readUf2(uf2([[0x20000000, 1]]))).toThrow(/outside the flash/);
    expect(() => readUf2(uf2([[BASE, 1], [BASE, 2]]))).toThrow(/twice/);
  });
});

describe('PICOBOOT', () => {
  it('packs a command like picoboot.h', () => {
    const packet = commandPacket(7, 0x05, Uint8Array.of(1, 2, 3, 4, 5, 6, 7, 8), 4096);
    const view = new DataView(packet.buffer);
    expect(packet.length).toBe(32);
    expect(view.getUint32(0, true)).toBe(0x431fd10b);
    expect(view.getUint32(4, true)).toBe(7);
    expect([packet[8], packet[9], packet[10], packet[11]]).toEqual([5, 8, 0, 0]);
    expect(view.getUint32(12, true)).toBe(4096);
    expect([...packet.subarray(16, 24)]).toEqual([1, 2, 3, 4, 5, 6, 7, 8]);
  });

  it('finds the vendor interface, not the drive', () => {
    expect(findInterface(new PretendBoard())).toEqual({ iface: 1, epIn: 4, epOut: 3 });
  });

  it('flashes, reads back and restarts a board', async () => {
    const board = new PretendBoard();
    const pages: [number, number][] = [];
    for (let a = 0; a < 20000; a += 256) pages.push([BASE + a, (a / 256) & 0xff]);
    pages.push([BASE + 0x100000, 0xab]);
    const ranges = flashRanges(readUf2(uf2(pages)));
    const boot = await Picoboot.connect(board);
    expect(board.claimed).toBe(1);
    const seen: [string, number][] = [];
    await flashBoard(boot, ranges, (step, f) => seen.push([step, f]));
    for (const r of ranges) expect(board.flash.subarray(r.addr - BASE, r.addr - BASE + r.data.length)).toEqual(r.data);
    expect(board.flash[0x100000 + 4096]).toBe(0x5a);              // flash after the last sector is untouched
    expect(board.log.slice(0, 4)).toEqual(['control 41', 'exclusive 1', 'exit_xip', 'erase 10000000 20480']);
    expect(board.log.at(-1)).toBe('reboot2 0 500');
    const fractions = seen.map(([, f]) => f);
    expect(fractions).toEqual([...fractions].sort((a, b) => a - b));
    expect(seen.at(-1)).toEqual(['restart', 1]);
    await boot.release();
    expect(board.opened).toBe(false);
  });

  it('reports a rejected restart and closes a device that cannot initialize', async () => {
    const board = new PretendBoard();
    const boot = await Picoboot.connect(board);
    board.rebootFails = true;
    await expect(boot.reboot()).rejects.toBeInstanceOf(PicobootError);
    await boot.release();

    const unavailable = new PretendBoard();
    unavailable.claimInterface = async () => { throw new Error('busy'); };
    await expect(Picoboot.connect(unavailable)).rejects.toMatchObject({ status: 'CLAIM' });
    expect(unavailable.opened).toBe(false);
  });

  it('stops issuing flash commands if the USB transfer stalls indefinitely', async () => {
    const board = new PretendBoard();
    const boot = await Picoboot.connect(board);
    board.transferOut = vi.fn(() => new Promise<never>(() => {}));
    vi.useFakeTimers();
    try {
      const run = flashBoard(boot, flashRanges(readUf2(uf2([[BASE, 1]]))), () => {});
      const rejected = expect(run).rejects.toMatchObject({ status: 'TIMEOUT' });
      await vi.advanceTimersByTimeAsync(10_000);
      await rejected;
      expect(board.transferOut).toHaveBeenCalledTimes(1);
    } finally {
      vi.useRealTimers();
      await boot.release();
    }
  });

  it('stops on a bad read-back and does not restart', async () => {
    const board = new PretendBoard();
    board.badRead = BASE + 300;
    const boot = await Picoboot.connect(board);
    await expect(flashBoard(boot, flashRanges(readUf2(uf2([[BASE, 1]]))), () => {})).rejects.toBeInstanceOf(VerifyError);
    expect(board.log.some((l) => l.startsWith('reboot2'))).toBe(false);
  });

  it('turns a stalled write into a plain error with the bootrom status', async () => {
    const board = new PretendBoard();
    board.failWriteAt = BASE;
    const boot = await Picoboot.connect(board);
    const run = flashBoard(boot, flashRanges(readUf2(uf2([[BASE, 1]]))), () => {});
    await expect(run).rejects.toBeInstanceOf(PicobootError);
    await expect(run).rejects.toThrow(/BAD_ALIGNMENT/);
  });
});

describe('the files and boards', () => {
  const bytes = new Uint8Array(512);
  const entry = async (): Promise<FirmwareEntry> => ({
    board: 'waveshare_rp2350_plus', label: 'Pico 2', file: '313box-cccccccccccc-cp10.3.2-waveshare_rp2350_plus-full.uf2',
    sha256: await sha256Hex(bytes), bytes: bytes.length, commit: 'c'.repeat(40),
  });

  it('knows a Pico 2 W from the choice, not the bootrom', async () => {
    const e = await entry();
    const w = { ...e, board: 'raspberry_pi_pico2_w', file: '313box-cccccccccccc-cp10.3.2-raspberry_pi_pico2_w-full.uf2' };
    expect(entryFor([e, w], 'pico2')).toBe(e);
    expect(entryFor([e, w], 'pico2w')).toBe(w);
    expect(entryFor([e], 'pico2w')).toBeNull();
  });

  it('tells RP2350 and RP2040 boot mode apart', () => {
    expect(deviceKind({ vendorId: 0x2e8a, productId: 0x000f })).toBe('rp2350-boot');
    expect(deviceKind({ vendorId: 0x2e8a, productId: 0x0003 })).toBe('rp2040-boot');
    expect(deviceKind({ vendorId: 0x2e8a, productId: 0x10b1 })).toBe('other');
    expect(deviceKind({ vendorId: 0x239a, productId: 0x8162 })).toBe('other');
  });

  it('checks size and sha256 before anything is written', async () => {
    const e = await entry();
    await expect(checkImage(bytes, e)).resolves.toBeUndefined();
    await expect(checkImage(new Uint8Array(512).fill(1), e)).rejects.toThrow(/checksum/);
    await expect(checkImage(new TextEncoder().encode('imag'), e)).rejects.toThrow(/bytes/);
  });

  it('downloads from the site and checks the file', async () => {
    const e = await entry();
    const get = (async (url: string) => (url === `firmware/${e.file}` ? new Response(bytes) : new Response('', { status: 404 }))) as typeof fetch;
    expect(await downloadImage(e, get)).toEqual(bytes);
    await expect(downloadImage({ ...e, file: 'gone.uf2' }, get)).rejects.toBeInstanceOf(FileProblem);
  });

  it('checks a release index: both boards, well formed, one commit', async () => {
    const e = await entry();
    const w = { ...e, board: 'raspberry_pi_pico2_w', file: '313box-cccccccccccc-cp10.3.2-raspberry_pi_pico2_w-full.uf2' };
    expect(parseIndex({ boards: [e, w] })).toEqual([e, w]);
    expect(() => parseIndex({ boards: [e] })).toThrow(/raspberry_pi_pico2_w/);
    expect(() => parseIndex({ boards: [e, e, w] })).toThrow(/exactly one/);
    expect(() => parseIndex({ boards: [{ ...e, file: '../other-file.uf2' }, w] })).toThrow(/malformed/);
    expect(() => parseIndex({ boards: [null, w] })).toThrow(/malformed/);
    expect(() => parseIndex({ boards: [e, { ...w, commit: 'd'.repeat(40), file: w.file.replace('cccccccccccc', 'dddddddddddd') }] })).toThrow(/commits/);
    expect(() => parseIndex(null)).toThrow(/boards/);
  });

  it('carries the release in the page, so a picked file never depends on the network', () => {
    expect(RELEASE.map((e) => e.board).sort()).toEqual(Object.values(BOARD_FOR).sort());
    expect(entryFor(RELEASE, 'pico2')?.file).toMatch(/-waveshare_rp2350_plus-full\.uf2$/);
    expect(entryFor(RELEASE, 'pico2w')?.file).toMatch(/-raspberry_pi_pico2_w-full\.uf2$/);
  });

  it('only takes a picked file that is the release image for the chosen board', async () => {
    const plus = combinedImage(1024 * 1024);
    const w = combinedImage(1540 * 1024);
    const release: FirmwareEntry[] = [
      { board: 'waveshare_rp2350_plus', label: 'Pico 2', file: '313box-cccccccccccc-cp10.3.2-waveshare_rp2350_plus-full.uf2', sha256: await sha256Hex(plus), bytes: plus.length, commit: 'c'.repeat(40) },
      { board: 'raspberry_pi_pico2_w', label: 'Pico 2 W', file: '313box-cccccccccccc-cp10.3.2-raspberry_pi_pico2_w-full.uf2', sha256: await sha256Hex(w), bytes: w.length, commit: 'c'.repeat(40) },
    ];
    await expect(checkPickedFile('anything.uf2', plus, 'pico2', release)).resolves.toBe(release[0].sha256);
    await expect(checkPickedFile('a.bin', plus, 'pico2', release)).rejects.toThrow(/\.uf2/);
    await expect(checkPickedFile(release[0].file, w, 'pico2', release)).rejects.toThrow(/for a Pico 2 W/);
    // Incomplete but self-consistent: a firmware start and a whole first drive sector, nothing else. It passes the
    // structure check and carries the right name, so only the release checksum can stop it.
    const consistent = combinedImage(1024 * 1024, [[BASE + 256, 7]]);
    expect(() => imagePages(consistent, 'pico2')).not.toThrow();
    // Cut short partway through, and firmware with no drive at all.
    const cut = plus.subarray(0, 512 * 3);
    const short = uf2([[BASE, 1]]);
    for (const bad of [consistent, cut, short]) {
      await expect(checkPickedFile(release[0].file, bad, 'pico2', release)).rejects.toThrow(/not the release file/);
    }
    // The same name with no release for the board at all is refused too.
    await expect(checkPickedFile(release[0].file, plus, 'pico2', [release[1]])).rejects.toThrow(/not the release file/);
  });

  it('requires the RP2350 drive label and boot marker for a browser copy', async () => {
    const dir = (name: string, info: string) => ({
      name,
      getFileHandle: async () => ({ getFile: async () => ({ text: async () => info }) }),
    }) as unknown as FileSystemDirectoryHandle;
    await expect(checkBootDrive(dir('RP2350', 'Model: Raspberry Pi RP2350\r\nBoard-ID: RP2350\r\n'))).resolves.toBeUndefined();
    await expect(checkBootDrive(dir('RP2350', 'Board-ID: RPI-RP2\n'))).rejects.toBeInstanceOf(FileProblem);
    await expect(checkBootDrive(dir('Desktop', 'Board-ID: RP2350\n'))).rejects.toBeInstanceOf(FileProblem);
  });

  it('reads what a box says it runs', () => {
    expect(parseFacts('BOX waveshare_rp2350_plus | 0.7.4 | 10.3.2-dirty on 2026-11-29\r\n')).toEqual({
      board: 'waveshare_rp2350_plus', engine: '0.7.4', circuitpython: '10.3.2-dirty on 2026-11-29',
    });
    expect(parseFacts('Traceback')).toBeNull();
  });
});

describe('the flash page images in the build', () => {
  async function release() {
    const plus = combinedImage(1024 * 1024);
    const w = combinedImage(1540 * 1024);
    const entries: FirmwareEntry[] = [
      { board: 'waveshare_rp2350_plus', label: 'Pico 2', file: '313box-cccccccccccc-cp10.3.2-waveshare_rp2350_plus-full.uf2', sha256: await sha256Hex(plus), bytes: plus.length, commit: 'c'.repeat(40) },
      { board: 'raspberry_pi_pico2_w', label: 'Pico 2 W', file: '313box-cccccccccccc-cp10.3.2-raspberry_pi_pico2_w-full.uf2', sha256: await sha256Hex(w), bytes: w.length, commit: 'c'.repeat(40) },
    ];
    const files = new Map<string, Uint8Array>([
      ['index.json', new TextEncoder().encode(JSON.stringify({ boards: entries }))],
      [entries[0].file, plus],
      [entries[1].file, w],
    ]);
    return { entries, files, read: (name: string) => files.get(name) };
  }

  it('passes when the index and both images match', async () => {
    const { entries, read } = await release();
    expect(checkFlashImages(read).map((i) => i.entry)).toEqual(entries);
  });

  it('fails without the index or without either board image', async () => {
    const r = await release();
    r.files.delete('index.json');
    expect(() => checkFlashImages(r.read)).toThrow(/index\.json is missing/);
    for (const n of [0, 1]) {
      const { entries, files, read } = await release();
      files.delete(entries[n].file);
      expect(() => checkFlashImages(read)).toThrow(new RegExp(`${entries[n].board} image .* is missing`));
    }
    const one = await release();
    one.files.set('index.json', new TextEncoder().encode(JSON.stringify({ boards: [one.entries[0]] })));
    expect(() => checkFlashImages(one.read)).toThrow(/raspberry_pi_pico2_w/);
  });

  it('fails when an image is not the one the index describes, or not a whole image', async () => {
    const { entries, files, read } = await release();
    files.set(entries[0].file, combinedImage(1024 * 1024, [[BASE + 256, 7]]));
    expect(() => checkFlashImages(read)).toThrow(/sha256|bytes/);
    const cut = await release();
    const short = uf2([[BASE, 1]]);
    cut.entries[1] = { ...cut.entries[1], sha256: await sha256Hex(short), bytes: short.length };
    cut.files.set('index.json', new TextEncoder().encode(JSON.stringify({ boards: cut.entries })));
    cut.files.set(cut.entries[1].file, short);
    expect(() => checkFlashImages(cut.read)).toThrow(/not a whole firmware \+ drive image/);
  });

  it('passes on the images kept in the repo, which the page carries as its release', () => {
    const dir = new URL('../../firmware/flash-images/', import.meta.url);
    const read = (name: string) => {
      try {
        return readFileSync(new URL(name, dir));
      } catch {
        return undefined;
      }
    };
    expect(checkFlashImages(read).map((i) => i.entry)).toEqual(RELEASE);
  });
});
