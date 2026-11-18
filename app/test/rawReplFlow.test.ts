import { describe, expect, it } from 'vitest';
import { saveFiles } from '../src/serial/rawRepl';
import type { Transport } from '../src/serial/connection';

/** A pretend box that answers the way CircuitPython's raw REPL does, and keeps the files it is told to write. */
class FakeBox implements Transport {
  quiet = false;
  written: string[] = [];
  private heard = '';
  private waiting: { pattern: string | RegExp; resolve: (s: string) => void }[] = [];
  failOn: string | null = null;

  mark() { this.heard = ''; }

  private reply(text: string) {
    this.heard += text;
    this.waiting = this.waiting.filter((w) => {
      const hit = typeof w.pattern === 'string' ? this.heard.includes(w.pattern) : w.pattern.test(this.heard);
      if (hit) w.resolve(this.heard);
      return !hit;
    });
  }

  async write(text: string) {
    if (text === '\x03\x03') this.reply('Press any key to enter the REPL.');
    else if (text === '\r') this.reply('>>> ');
    else if (text === '\x01') this.reply('raw REPL; CTRL-B to exit\r\n>');
    else if (text.endsWith('\x04') && text.length > 1) {
      this.written.push(text.slice(0, -1));
      const bad = this.failOn && text.includes(this.failOn);
      this.reply(bad ? 'OK\x04Traceback: OSError\x04>' : 'OK\x04\x04>');
    }
  }

  waitFor(pattern: string | RegExp): Promise<string> {
    return new Promise((resolve) => {
      this.waiting.push({ pattern, resolve });
      this.reply('');
    });
  }
}

describe('saving files with a pretend box', () => {
  it('runs every script in order, then leaves raw mode and reboots', async () => {
    const box = new FakeBox();
    const sent: string[] = [];
    const write = box.write.bind(box);
    box.write = async (t) => { sent.push(t); await write(t); };
    await saveFiles(box, [{ path: '/my_box.py', data: 'import box\n' }]);
    expect(box.written[0]).toContain('open("/my_box.py.tmp", "wb")');
    expect(box.written[box.written.length - 1]).toContain('os.rename');
    expect(sent.slice(-2)).toEqual(['\x02', '\x04']);
    expect(box.quiet).toBe(false);
  });

  it('still restarts the engine and un-pauses the link when the box refuses a script', async () => {
    const box = new FakeBox();
    box.failOn = 'os.rename';
    const sent: string[] = [];
    const write = box.write.bind(box);
    box.write = async (t) => { sent.push(t); await write(t); };
    await expect(saveFiles(box, [{ path: '/project.json', data: '{}' }])).rejects.toThrow('OSError');
    expect(sent.slice(-2)).toEqual(['\x02', '\x04']);
    expect(box.quiet).toBe(false);
  });

  it('reports progress up to 1', async () => {
    const box = new FakeBox();
    const steps: number[] = [];
    await saveFiles(box, [{ path: '/a.txt', data: 'a' }, { path: '/b.txt', data: 'b' }], (f) => steps.push(f));
    expect(steps[steps.length - 1]).toBe(1);
    expect(steps).toEqual([...steps].sort((x, y) => x - y));
  });
});
