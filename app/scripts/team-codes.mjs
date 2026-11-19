// Prints random team codes for the mentor cards: `node scripts/team-codes.mjs 16`. Paste the comma line into the
// TEAM_CODES env var on Vercel. 8 characters from 32 letters and digits (no I, L, O or U, so none look alike) is
// about a trillion choices per code, too many to guess even before the wrong-code limit.
import { randomInt } from 'node:crypto';

const ALPHABET = '0123456789ABCDEFGHJKMNPQRSTVWXYZ';
const count = Number(process.argv[2] ?? 16);
const codes = Array.from({ length: count }, () => Array.from({ length: 8 }, () => ALPHABET[randomInt(32)]).join(''));
console.log(codes.join('\n'));
console.log(`\nTEAM_CODES=${codes.join(',')}`);
