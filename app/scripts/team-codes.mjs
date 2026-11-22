// Prints random team codes for the mentor cards: `node scripts/team-codes.mjs 16` (15 teams plus 1 spare). Paste the comma line into the
// TEAM_CODES env var on Vercel. 8 characters from 32 letters and digits (no I, L, O or U, so none look alike) is
// about a trillion choices per code. There is no wrong-code limit: that space is the defence against guessing, and a
// Vercel WAF rate rule on /api/ask (docs/chromebook-setup.md) is the defence against a flood of requests.
import { randomInt } from 'node:crypto';

const ALPHABET = '0123456789ABCDEFGHJKMNPQRSTVWXYZ';
const count = Number(process.argv[2] ?? 16);
const codes = Array.from({ length: count }, () => Array.from({ length: 8 }, () => ALPHABET[randomInt(32)]).join(''));
console.log(codes.join('\n'));
console.log(`\nTEAM_CODES=${codes.join(',')}`);
