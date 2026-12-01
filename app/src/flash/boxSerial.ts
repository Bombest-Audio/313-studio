// The two things the flash page does with a box that already runs the event firmware, over Web Serial:
// restart it into flash mode (no BOOTSEL press needed), and after a flash, ask it what it runs.
import { BoxConnection } from '../serial/connection';
import { CTRL_B, CTRL_D, enterRawRepl, execRaw } from '../serial/rawRepl';

// The same three lines flash_box.py sends (REBOOT_TO_BOOT_DRIVE).
export const REBOOT_TO_BOOT = 'import microcontroller\nmicrocontroller.on_next_reset(microcontroller.RunMode.UF2)\nmicrocontroller.reset()\n';
export const WHAT_IT_RUNS = 'import os, board\ntry:\n    import box\n    v = box.VERSION\nexcept Exception:\n    v = "none"\nprint("BOX", board.board_id, "|", v, "|", os.uname().version)\n';

export interface BoxFacts {
  board: string;
  engine: string;
  circuitpython: string;
}

export function parseFacts(text: string): BoxFacts | null {
  const m = /BOX (\S+) \| (\S+) \| (.+)/.exec(text);
  return m ? { board: m[1], engine: m[2], circuitpython: m[3].trim() } : null;
}

/** Restart a running box into its boot drive. The port goes away as it restarts, which is the sign it worked. */
export async function restartIntoFlashMode(conn: BoxConnection): Promise<void> {
  conn.quiet = true;
  await enterRawRepl(conn);
  await conn.write(REBOOT_TO_BOOT + CTRL_D);
  await new Promise((r) => setTimeout(r, 300));
  await conn.close();
}

/** Ask a box what board, engine and CircuitPython it runs, then let it start the engine again. */
export async function readFacts(conn: BoxConnection): Promise<BoxFacts | null> {
  conn.quiet = true;
  try {
    await enterRawRepl(conn);
    const out = await execRaw(conn, WHAT_IT_RUNS, 8000);
    return parseFacts(out);
  } finally {
    await conn.write(CTRL_B).catch(() => undefined);
    await conn.write(CTRL_D).catch(() => undefined);
    conn.quiet = false;
  }
}
