import { FileProblem } from './firmware';

export async function checkBootDrive(directory: FileSystemDirectoryHandle): Promise<void> {
  const marker = await directory.getFileHandle('INFO_UF2.TXT');
  const info = await (await marker.getFile()).text();
  if (directory.name !== 'RP2350' || !/^Board-ID:[ \t]*RP2350[ \t]*\r?$/m.test(info)) {
    throw new FileProblem('Pick the RP2350 boot drive.');
  }
}
