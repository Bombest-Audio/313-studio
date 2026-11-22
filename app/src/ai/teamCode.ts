// The team code from the mentor's card. It is kept on this Chromebook only, and sent with each AI helper ask so the
// server can count asks per team. It is not part of the project file, so exporting a project never shares it.
import { load, store } from '../storage';

const KEY = 'teamcode';

export function getTeamCode(): string {
  const code = load<unknown>(KEY, '');
  return typeof code === 'string' ? code : '';
}

export function setTeamCode(code: string) {
  store(KEY, code.trim().toUpperCase().slice(0, 12));
}
