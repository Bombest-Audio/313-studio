// The two things the flash page does with a box that already runs the event firmware, over Web Serial:
// restart it into flash mode (no BOOTSEL press needed), and after a flash, ask it what it runs.
import { BoxConnection } from '../serial/connection';
import { CTRL_B, CTRL_D, enterRawRepl, execRaw } from '../serial/rawRepl';
import { BOARD_FOR } from './firmware';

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

async function resumeEngine(conn: BoxConnection) {
  await conn.write(CTRL_B).catch(() => undefined);
  await conn.write(CTRL_D).catch(() => undefined);
  conn.quiet = false;
}

async function runningBoxFacts(conn: BoxConnection): Promise<BoxFacts> {
  const facts = parseFacts(await execRaw(conn, WHAT_IT_RUNS, 8000));
  if (!facts || facts.engine === 'none' || !Object.values(BOARD_FOR).includes(facts.board)) {
    throw new Error('This port is not running supported 313 Box firmware.');
  }
  return facts;
}

/** Restart a supported running box and wait for its serial connection to close. */
export async function restartIntoFlashMode(conn: BoxConnection): Promise<void> {
  conn.quiet = true;
  try {
    await enterRawRepl(conn);
    await runningBoxFacts(conn);
    await new Promise<void>((resolve, reject) => {
      const timer = setTimeout(() => reject(new Error('The serial connection stayed open.')), 4000);
      conn.onClose = () => {
        clearTimeout(timer);
        resolve();
      };
      void conn.write(REBOOT_TO_BOOT + CTRL_D).catch((error) => {
        clearTimeout(timer);
        reject(error);
      });
    });
  } catch (error) {
    await resumeEngine(conn);
    throw error;
  } finally {
    await conn.close();
  }
}

/** Ask a box what board, engine and CircuitPython it runs, then let it start the engine again. */
export async function readFacts(conn: BoxConnection): Promise<BoxFacts> {
  conn.quiet = true;
  try {
    await enterRawRepl(conn);
    return await runningBoxFacts(conn);
  } finally {
    await resumeEngine(conn);
  }
}
