// Renders each tile group to a PNG contact sheet. Usage: node shots.js <outdir>
// No dependencies: PNG is written by hand with node's zlib.
const fs = require('fs'), zlib = require('zlib'), path = require('path');
global.window = {};
require('./box-render.js'); require('./box-states.js');
const B = window.BOX;
const out = process.argv[2] || '.';
const S = 3, COLS = 2, PAD = 12, BEZ = 8;
const ON = [0xE9, 0xF1, 0xFF], OFF = [0x0D, 0x10, 0x15], GAP = [0x05, 0x06, 0x07], BG = [0x14, 0x17, 0x1C];
const crcT = new Uint32Array(256).map((_, n) => { let c = n; for (let k = 0; k < 8; k++) c = c & 1 ? 0xEDB88320 ^ (c >>> 1) : c >>> 1; return c >>> 0; });
function crc(b) { let c = 0xFFFFFFFF; for (const x of b) c = crcT[(c ^ x) & 255] ^ (c >>> 8); return (c ^ 0xFFFFFFFF) >>> 0; }
function chunk(t, d) { const l = Buffer.alloc(4); l.writeUInt32BE(d.length); const td = Buffer.concat([Buffer.from(t), d]); const c = Buffer.alloc(4); c.writeUInt32BE(crc(td)); return Buffer.concat([l, td, c]); }
function png(w, h, rgb) {
  const raw = Buffer.alloc((w * 3 + 1) * h);
  for (let y = 0; y < h; y++) { raw[y * (w * 3 + 1)] = 0; rgb.copy(raw, y * (w * 3 + 1) + 1, y * w * 3, (y + 1) * w * 3); }
  const ihdr = Buffer.alloc(13); ihdr.writeUInt32BE(w, 0); ihdr.writeUInt32BE(h, 4); ihdr[8] = 8; ihdr[9] = 2;
  return Buffer.concat([Buffer.from([137, 80, 78, 71, 13, 10, 26, 10]), chunk('IHDR', ihdr), chunk('IDAT', zlib.deflateSync(raw)), chunk('IEND', Buffer.alloc(0))]);
}
const tw = 128 * S + BEZ * 2, th = 64 * S + BEZ * 2;
let n = 0;
for (const g of B.groups) {
  const rows = Math.ceil(g.tiles.length / COLS);
  const W = PAD + COLS * (tw + PAD), H = PAD + rows * (th + PAD);
  const img = Buffer.alloc(W * H * 3);
  for (let i = 0; i < W * H; i++) img.set(BG, i * 3);
  g.tiles.forEach((t, i) => {
    const fb = new Uint8Array(8192);
    t.draw(fb, t.loop ? t.loop * 0.3 : t.t);
    const ox = PAD + (i % COLS) * (tw + PAD), oy = PAD + Math.floor(i / COLS) * (th + PAD);
    for (let y = 0; y < th; y++) for (let x = 0; x < tw; x++) img.set([5, 6, 7], ((oy + y) * W + ox + x) * 3);
    for (let y = 0; y < 64 * S; y++) for (let x = 0; x < 128 * S; x++) {
      const gap = x % S === S - 1 || y % S === S - 1;
      img.set(gap ? GAP : (fb[Math.floor(y / S) * 128 + Math.floor(x / S)] ? ON : OFF), ((oy + BEZ + y) * W + ox + BEZ + x) * 3);
    }
  });
  const f = path.join(out, String(++n).padStart(2, '0') + '-' + g.title.toLowerCase().replace(/[^a-z0-9]+/g, '-').replace(/^-|-$/g, '') + '.png');
  fs.writeFileSync(f, png(W, H, img));
  console.log(f, g.tiles.map(t => t.id).join(' '));
}
