// Draws every tile in the mock, captures the view each one hands to drawView, and writes
// [{id, t, loop, calls, view, bits}] as JSON. compare.py reads it. Usage: node dump-mock.js <out.json>
const path = __dirname + '/';
global.window = {};
require(path + 'box-render.js');
const R = window.BOX.R, orig = R.drawView;
let cap = [];
R.drawView = function (fb, v) { cap.push(JSON.parse(JSON.stringify(v))); return orig(fb, v); };
require(path + 'box-states.js');
const out = [];
for (const g of window.BOX.groups) for (const t of g.tiles) {
  // Animated tiles are sampled 16 times across their loop.
  const times = t.loop ? Array.from({ length: 16 }, (_, i) => i * (t.loop / 16)) : [t.t];
  for (const tm of times) {
    cap = [];
    const fb = new Uint8Array(8192);
    t.draw(fb, tm);
    out.push({ id: t.id, t: tm, loop: t.loop, calls: cap.length, view: cap.length === 1 ? cap[0] : null, bits: Array.from(fb).join('') });
  }
}
require('fs').writeFileSync(process.argv[2], JSON.stringify(out));
console.log('frames', out.length, 'with one view', out.filter(o => o.view).length);
