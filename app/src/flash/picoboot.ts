// The RP2350 bootrom's PICOBOOT USB interface, spoken over WebUSB. Protocol: pico-sdk
// src/common/boot_picoboot_headers/include/boot/picoboot.h and the RP2350 datasheet, section 5.6 (USB PICOBOOT).
// Each command is a 32-byte packet on the bulk OUT endpoint, then the data (OUT for writes, IN for reads), then a
// zero-length packet the other way to finish it. picotool does the same (picoboot_connection.c).
// `PicobootDevice` is the small part of USBDevice this needs, so tests can stand in for a board.
export const RASPBERRY_PI_VID = 0x2e8a;
export const RP2350_BOOT_PID = 0x000f;
export const RP2040_BOOT_PID = 0x0003;

export const PICOBOOT_MAGIC = 0x431fd10b;
export const PC = {
  EXCLUSIVE_ACCESS: 0x01,
  FLASH_ERASE: 0x03,
  READ: 0x84,
  WRITE: 0x05,
  EXIT_XIP: 0x06,
  REBOOT2: 0x0a,
} as const;
const IF_RESET = 0x41;
const USB_TIMEOUT_MS = 10_000;
const IF_CMD_STATUS = 0x42;
export const EXCLUSIVE = 1;
export const REBOOT2_NORMAL = 0x0;

const STATUS_NAMES = [
  'OK', 'UNKNOWN_CMD', 'INVALID_CMD_LENGTH', 'INVALID_TRANSFER_LENGTH', 'INVALID_ADDRESS', 'BAD_ALIGNMENT',
  'INTERLEAVED_WRITE', 'REBOOTING', 'UNKNOWN_ERROR', 'INVALID_STATE', 'NOT_PERMITTED', 'INVALID_ARG',
  'BUFFER_TOO_SMALL', 'PRECONDITION_NOT_MET', 'MODIFIED_DATA', 'INVALID_DATA', 'NOT_FOUND', 'UNSUPPORTED_MODIFICATION',
];

function withDeadline<T>(operation: Promise<T>): Promise<T> {
  return new Promise((resolve, reject) => {
    const timeout = setTimeout(() => reject(new PicobootError('The board stopped answering over USB.', 'TIMEOUT')), USB_TIMEOUT_MS);
    void operation.then(resolve, reject).finally(() => clearTimeout(timeout));
  });
}

export type PicobootDevice = Pick<USBDevice,
  'configuration' | 'opened' | 'open' | 'close' | 'selectConfiguration' | 'claimInterface' | 'releaseInterface' |
  'transferIn' | 'transferOut' | 'controlTransferIn' | 'controlTransferOut' | 'clearHalt'>;

export class PicobootError extends Error {
  constructor(message: string, readonly status?: string) {
    super(message);
  }
}

/** The 32-byte command packet. args: up to 16 bytes. */
export function commandPacket(token: number, id: number, args: Uint8Array, transferLength: number): Uint8Array {
  if (args.length > 16) throw new Error('PICOBOOT arguments are at most 16 bytes');
  const out = new Uint8Array(32);
  const view = new DataView(out.buffer);
  view.setUint32(0, PICOBOOT_MAGIC, true);
  view.setUint32(4, token >>> 0, true);
  out[8] = id;
  out[9] = args.length;
  view.setUint32(12, transferLength, true);
  out.set(args, 16);
  return out;
}

export function words(...values: number[]): Uint8Array {
  const out = new Uint8Array(values.length * 4);
  const view = new DataView(out.buffer);
  values.forEach((v, i) => view.setUint32(i * 4, v >>> 0, true));
  return out;
}

/** The vendor interface (class 0xFF) and its two bulk endpoints. */
export function findInterface(device: PicobootDevice): { iface: number; epIn: number; epOut: number } | null {
  for (const iface of device.configuration?.interfaces ?? []) {
    const alt = iface.alternate;
    if (alt.interfaceClass !== 0xff) continue;
    const epIn = alt.endpoints.find((e) => e.direction === 'in' && e.type === 'bulk');
    const epOut = alt.endpoints.find((e) => e.direction === 'out' && e.type === 'bulk');
    if (epIn && epOut) return { iface: iface.interfaceNumber, epIn: epIn.endpointNumber, epOut: epOut.endpointNumber };
  }
  return null;
}

export class Picoboot {
  private token = 1;

  private constructor(private device: PicobootDevice, readonly iface: number, private epIn: number, private epOut: number) {}

  /** Open the device and claim its PICOBOOT interface. Throws PicobootError with a plain reason. */
  static async connect(device: PicobootDevice): Promise<Picoboot> {
    try {
      if (!device.opened) await withDeadline(device.open());
      if (!device.configuration) await withDeadline(device.selectConfiguration(1));
      const found = findInterface(device);
      if (!found) throw new PicobootError('This board has no PICOBOOT interface.');
      try {
        await withDeadline(device.claimInterface(found.iface));
      } catch (error) {
        throw new PicobootError(`The computer would not let this page use the board (${String(error)}).`, 'CLAIM');
      }
      const boot = new Picoboot(device, found.iface, found.epIn, found.epOut);
      await boot.reset();
      return boot;
    } catch (error) {
      await withDeadline(device.close()).catch(() => undefined);
      throw error;
    }
  }

  /** Clear any half-finished command, the way picotool starts. */
  async reset() {
    const result = await withDeadline(this.device.controlTransferOut(
      { requestType: 'vendor', recipient: 'interface', request: IF_RESET, value: 0, index: this.iface },
    ));
    if (result.status !== 'ok') throw new PicobootError('The board did not reset its USB flash connection.');
  }

  async status(): Promise<{ token: number; status: string; cmd: number; inProgress: boolean } | null> {
    try {
      const got = await withDeadline(this.device.controlTransferIn(
        { requestType: 'vendor', recipient: 'interface', request: IF_CMD_STATUS, value: 0, index: this.iface }, 16));
      if (got.status !== 'ok' || !got.data || got.data.byteLength < 16) return null;
      const code = got.data.getUint32(4, true);
      return { token: got.data.getUint32(0, true), status: STATUS_NAMES[code] ?? `status ${code}`, cmd: got.data.getUint8(8), inProgress: got.data.getUint8(9) !== 0 };
    } catch {
      return null;
    }
  }

  private async fail(what: string): Promise<never> {
    const status = await this.status();
    try {
      await withDeadline(this.device.clearHalt('in', this.epIn));
      await withDeadline(this.device.clearHalt('out', this.epOut));
      await this.reset();
    } catch {
      /* the board may have gone */
    }
    throw new PicobootError(`${what} failed${status ? ` (${status.status})` : ''}.`, status?.status);
  }

  private async transfer<T>(operation: Promise<T>): Promise<T | null> {
    try {
      return await withDeadline(operation);
    } catch (error) {
      // A timed-out transfer may still be pending. Stop here and close the device.
      if (error instanceof PicobootError && error.status === 'TIMEOUT') throw error;
      return null;
    }
  }

  /** Send one command. Returns the IN data for reads. */
  async command(id: number, args: Uint8Array, out?: Uint8Array, inLength = 0): Promise<Uint8Array> {
    const length = out ? out.length : inLength;
    const token = this.token++;
    const name = `Command 0x${id.toString(16)}`;
    const sent = await this.transfer(this.device.transferOut(this.epOut, commandPacket(token, id, args, length) as Uint8Array<ArrayBuffer>));
    if (!sent || sent.status !== 'ok' || sent.bytesWritten !== 32) return this.fail(name);
    let data = new Uint8Array(0);
    if (out && out.length) {
      const wrote = await this.transfer(this.device.transferOut(this.epOut, out as Uint8Array<ArrayBuffer>));
      if (!wrote || wrote.status !== 'ok' || wrote.bytesWritten !== out.length) return this.fail(name);
    } else if (inLength) {
      const got = await this.transfer(this.device.transferIn(this.epIn, inLength));
      if (!got || got.status !== 'ok' || !got.data || got.data.byteLength !== inLength) return this.fail(name);
      data = new Uint8Array(got.data.buffer, got.data.byteOffset, got.data.byteLength).slice();
    }
    // The finishing zero-length packet goes the other way from the data.
    if (id & 0x80) {
      const ack = await this.transfer(this.device.transferOut(this.epOut, new Uint8Array(0)));
      if (!ack || ack.status !== 'ok') return this.fail(name);
    } else {
      const ack = await this.transfer(this.device.transferIn(this.epIn, 1));
      if (!ack || ack.status !== 'ok' || ack.data?.byteLength !== 0) return this.fail(name);
    }
    return data;
  }

  exclusive(level = EXCLUSIVE) {
    return this.command(PC.EXCLUSIVE_ACCESS, Uint8Array.of(level));
  }

  exitXip() {
    return this.command(PC.EXIT_XIP, new Uint8Array(0));
  }

  erase(addr: number, size: number) {
    return this.command(PC.FLASH_ERASE, words(addr, size));
  }

  write(addr: number, data: Uint8Array) {
    return this.command(PC.WRITE, words(addr, data.length), data);
  }

  read(addr: number, size: number) {
    return this.command(PC.READ, words(addr, size), undefined, size);
  }

  /** Request restart after a delay so the bootrom can acknowledge the command before disconnecting. */
  async reboot(delayMs = 500) {
    await this.command(PC.REBOOT2, words(REBOOT2_NORMAL, delayMs, 0, 0));
  }

  async release() {
    await withDeadline(this.device.releaseInterface(this.iface)).catch(() => undefined);
    await withDeadline(this.device.close()).catch(() => undefined);
  }
}
