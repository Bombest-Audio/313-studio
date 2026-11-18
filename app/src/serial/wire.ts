// The two ways text gets to and from a box: a real USB serial port, or the pretend box in firmware/sim over a WebSocket.
// BoxConnection (connection.ts) only sees this small shape, so everything above it works the same on both.
export interface Wire {
  onData: (text: string) => void;
  onClose: () => void;
  open(): Promise<void>;
  write(text: string): Promise<void>;
  close(): Promise<void>;
}

export class SerialWire implements Wire {
  onData: (text: string) => void = () => {};
  onClose: () => void = () => {};
  private writer: WritableStreamDefaultWriter<Uint8Array> | null = null;
  private reader: ReadableStreamDefaultReader<Uint8Array> | null = null;
  private encoder = new TextEncoder();

  constructor(private port: SerialPort) {}

  async open() {
    await this.port.open({ baudRate: 115200 });   // ignored by USB CDC, required by the API
    this.writer = this.port.writable!.getWriter();
    void this.readLoop();
  }

  private async readLoop() {
    const decoder = new TextDecoder();
    this.reader = this.port.readable!.getReader();
    try {
      for (;;) {
        const { value, done } = await this.reader.read();
        if (done) break;
        this.onData(decoder.decode(value, { stream: true }));
      }
    } catch {
      // unplugged or closed
    } finally {
      this.reader.releaseLock();
      this.onClose();
    }
  }

  async write(text: string) {
    await this.writer!.write(this.encoder.encode(text));
  }

  async close() {
    try {
      await this.reader?.cancel();
      this.writer?.releaseLock();
      await this.port.close();
    } catch {
      /* already gone */
    }
  }
}

export class SocketWire implements Wire {
  onData: (text: string) => void = () => {};
  onClose: () => void = () => {};
  private socket: WebSocket | null = null;

  constructor(private url: string) {}

  open(): Promise<void> {
    return new Promise((resolve, reject) => {
      const socket = new WebSocket(this.url);
      this.socket = socket;
      socket.onopen = () => resolve();
      socket.onerror = () => reject(new Error(`No pretend box at ${this.url}. Start it with: python3 firmware/sim/serve.py`));
      socket.onmessage = (e) => this.onData(String(e.data));
      socket.onclose = () => this.onClose();
    });
  }

  async write(text: string) {
    this.socket?.send(text);
  }

  async close() {
    this.socket?.close();
  }
}
