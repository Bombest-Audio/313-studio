global.window = {};
require('./box-render.js'); require('./box-states.js');
const B = window.BOX; let n = 0;
function ascii(fb) { let s = ''; for (let y = 0; y < 64; y++) { for (let x = 0; x < 128; x++) s += fb[y * 128 + x] ? '#' : '.'; s += '\n'; } return s; }
const want = process.argv.slice(2);
for (const g of B.groups) for (const t of g.tiles) {
  const fb = new Uint8Array(8192);
  const times = t.loop ? [0, t.loop * 0.3, t.loop * 0.9] : [t.t];
  for (const tm of times) { fb.fill(0); t.draw(fb, tm); }
  n++;
  if (want.indexOf(t.id) >= 0) console.log(t.id + ' ' + t.title + '\n' + ascii(fb));
}
console.log('tiles', n);
