/* 313 Box screen renderer: F57 pixel type, pad tiles, the step row, the takeover, and the boot sequence.
   Everything draws into a 128x64 byte array (1 = lit). Mirrors docs/box-ux.md section B (the minimal design). */
(function () {
  'use strict';
  var W = 128, H = 64;
  var BOX = (window.BOX = window.BOX || {});

  /* ---------- F57: 5x7 glyphs, drawn in 6x8 tiles (glyph rows 1-7 of the tile) ---------- */
  var GL = {};
  function g(ch, s) { GL[ch] = s.split('/'); }
  g('A', '.###./#...#/#...#/#####/#...#/#...#/#...#');
  g('B', '####./#...#/#...#/####./#...#/#...#/####.');
  g('C', '.###./#...#/#..../#..../#..../#...#/.###.');
  g('D', '####./#...#/#...#/#...#/#...#/#...#/####.');
  g('E', '#####/#..../#..../####./#..../#..../#####');
  g('F', '#####/#..../#..../####./#..../#..../#....');
  g('G', '.###./#...#/#..../#.###/#...#/#...#/.###.');
  g('H', '#...#/#...#/#...#/#####/#...#/#...#/#...#');
  g('I', '.###./..#../..#../..#../..#../..#../.###.');
  g('J', '..###/...#./...#./...#./...#./#..#./.##..');
  g('K', '#...#/#..#./#.#../##.../#.#../#..#./#...#');
  g('L', '#..../#..../#..../#..../#..../#..../#####');
  g('M', '#...#/##.##/#.#.#/#.#.#/#...#/#...#/#...#');
  g('N', '#...#/##..#/##..#/#.#.#/#..##/#..##/#...#');
  g('O', '.###./#...#/#...#/#...#/#...#/#...#/.###.');
  g('P', '####./#...#/#...#/####./#..../#..../#....');
  g('Q', '.###./#...#/#...#/#...#/#.#.#/#..#./.##.#');
  g('R', '####./#...#/#...#/####./#.#../#..#./#...#');
  g('S', '.####/#..../#..../.###./....#/....#/####.');
  g('T', '#####/..#../..#../..#../..#../..#../..#..');
  g('U', '#...#/#...#/#...#/#...#/#...#/#...#/.###.');
  g('V', '#...#/#...#/#...#/#...#/#...#/.#.#./..#..');
  g('W', '#...#/#...#/#...#/#.#.#/#.#.#/##.##/#...#');
  g('X', '#...#/#...#/.#.#./..#../.#.#./#...#/#...#');
  g('Y', '#...#/#...#/.#.#./..#../..#../..#../..#..');
  g('Z', '#####/....#/...#./..#../.#.../#..../#####');
  g('0', '.###./#...#/#..##/#.#.#/##..#/#...#/.###.');
  g('1', '..#../.##../..#../..#../..#../..#../.###.');
  g('2', '.###./#...#/....#/...#./..#../.#.../#####');
  g('3', '####./....#/....#/.###./....#/....#/####.');
  g('4', '...#./..##./.#.#./#..#./#####/...#./...#.');
  g('5', '#####/#..../####./....#/....#/#...#/.###.');
  g('6', '.###./#..../#..../####./#...#/#...#/.###.');
  g('7', '#####/....#/...#./..#../.#.../.#.../.#...');
  g('8', '.###./#...#/#...#/.###./#...#/#...#/.###.');
  g('9', '.###./#...#/#...#/.####/....#/....#/.###.');
  g(' ', '...../...../...../...../...../...../.....');
  g('+', '...../..#../..#../#####/..#../..#../.....');
  g('-', '...../...../...../#####/...../...../.....');
  g('%', '##..#/##..#/...#./..#../.#.../#..##/#..##');
  g('>', '.#.../..#../...#./....#/...#./..#../.#...');
  g('<', '...#./..#../.#.../#..../.#.../..#../...#.');
  g(':', '...../..#../..#../...../..#../..#../.....');
  g('.', '...../...../...../...../...../...../..#..');
  g('/', '....#/....#/...#./..#../.#.../#..../#....');
  g('!', '..#../..#../..#../..#../..#../...../..#..');
  g('?', '.###./#...#/....#/...#./..#../...../..#..');
  g('#', '.#.#./.#.#./#####/.#.#./#####/.#.#./.#.#.');
  g('=', '...../...../#####/...../#####/...../.....');
  var PLAY = '▶', STOP = '■', REC = '●';
  g(PLAY, '#..../##.../###../####./###../##.../#....');
  g(STOP, '...../#####/#####/#####/#####/#####/.....');
  g(REC, '...../.###./#####/#####/#####/.###./.....');

  /* ---------- pixel helpers ---------- */
  function px(fb, x, y, v) { if (x >= 0 && x < W && y >= 0 && y < H) fb[y * W + x] = v; }
  function xr(fb, x, y) { if (x >= 0 && x < W && y >= 0 && y < H) fb[y * W + x] ^= 1; }
  function rect(fb, x, y, w, h, v) { for (var j = 0; j < h; j++) for (var i = 0; i < w; i++) px(fb, x + i, y + j, v); }
  function rectO(fb, x, y, w, h) {
    for (var i = 0; i < w; i++) { px(fb, x + i, y, 1); px(fb, x + i, y + h - 1, 1); }
    for (var j = 0; j < h; j++) { px(fb, x, y + j, 1); px(fb, x + w - 1, y + j, 1); }
  }
  function glyph(fb, ch, x, y, s, v) {
    var r = GL[ch] || GL[' '];
    for (var rr = 0; rr < 7; rr++) for (var c = 0; c < 5; c++) if (r[rr].charAt(c) === '#') rect(fb, x + c * s, y + rr * s, s, s, v);
  }
  // F57 text in 6x8 tiles at (x, y). inv: white tile, black glyph.
  function t57(fb, str, x, y, inv) {
    str = String(str);
    if (inv) rect(fb, x, y, str.length * 6, 8, 1);
    for (var i = 0; i < str.length; i++) glyph(fb, str.charAt(i), x + i * 6, y + 1, 1, inv ? 0 : 1);
  }
  // F57B text at scale s in 6x7 tiles (12x14 at scale 2).
  function t57b(fb, str, x, y, s, v) {
    str = String(str);
    for (var i = 0; i < str.length; i++) glyph(fb, str.charAt(i), x + i * 6 * s, y, s, v == null ? 1 : v);
  }

  /* ---------- pad tiles (12x12), the step row, the strips and the takeover ---------- */
  var BAYER = [[0, 8, 2, 10], [12, 4, 14, 6], [3, 11, 1, 9], [15, 7, 13, 5]];
  var GX = 37, GP = 14, TS = 12;           // grid origin x, pitch, tile size
  var ROW_Y = 58;                          // step row top
  function padXY(n) { return [GX + GP * (n % 4), GP * (3 - Math.floor(n / 4))]; }
  // Hide the pixels of an area whose Bayer value is below `level` (0, 4, 8, 12 or 16).
  function dither(fb, x, y, w, h, level) {
    for (var j = 0; j < h; j++) for (var i = 0; i < w; i++) if (BAYER[(y + j) & 3][(x + i) & 3] < level) px(fb, x + i, y + j, 0);
  }
  function padTileAt(fb, x, y, code, fade) {
    switch (code) {
      case 'D': rect(fb, x + 5, y + 5, 2, 2, 1); break;
      case 'O': rectO(fb, x, y, TS, TS); break;
      case 'S': rect(fb, x, y, TS, TS, 1); if (fade) dither(fb, x, y, TS, TS, fade * 4); break;
      case 'M': rectO(fb, x, y, TS, TS); rect(fb, x + 5, y + 5, 2, 2, 1); break;
      case 'H': rect(fb, x, y, TS, TS, 1); rect(fb, x + 4, y + 4, 4, 4, 0); break;
      case 'C': rectO(fb, x, y, TS, TS); rect(fb, x + 4, y + 4, 4, 4, 1); break;
      case 'X': for (var i = 0; i < 5; i++) { px(fb, x + 3 + i, y + 3 + i, 1); px(fb, x + 7 - i, y + 3 + i, 1); } break;
      case 'P': rect(fb, x + 3, y + 6, 7, 1, 1); rect(fb, x + 6, y + 3, 1, 7, 1); break;
      default: break;
    }
  }
  // flags: ON = 1, HEAD = 4. The splash's step art, moved down to y58.
  function rowCellAt(fb, k, flags) {
    var x = 1 + 8 * k;
    if (flags & 4) rect(fb, x, ROW_Y, 6, 6, 1);
    else if (flags & 1) rectO(fb, x, ROW_Y, 6, 6);
    else rect(fb, x, ROW_Y + 5, 6, 1, 1);
  }

  function drawTake(fb, tk, dx) {
    dx = dx || 0;
    var label = String(tk.label || '').slice(0, 10), value = String(tk.value || '').slice(0, 10), inv = tk.style === 'inv';
    var arrow = tk.arrow || '';
    if (inv) rect(fb, 0, 4, 128, 40, 1);
    var v = inv ? 0 : 1;
    if (label) {
      var lx = Math.round((128 - label.length * 6) / 2);
      for (var i = 0; i < label.length; i++) glyph(fb, label.charAt(i), lx + i * 6 + dx, 9, 1, v);
    }
    if (tk.bar != null) {
      rectO(fb, 14, 24, 100, 12);
      var fw = Math.round(96 * tk.bar);
      rect(fb, 16, 26, fw, 8, 1);
    }
    if (value) {
      var s = value.length <= (arrow ? 5 : 6) ? 3 : 2;
      var vx = Math.round((128 - value.length * 6 * s) / 2), vy = s === 3 ? 20 : 24;
      t57b(fb, value, vx + dx, vy, s, v);
    }
    if (arrow) t57b(fb, arrow, arrow === '<' ? 3 : 113, 24, 2, v);
  }

  // View = {label:[text,style], note, marks:{shift,hook}, grid, row, take}; extras for the mock only:
  // fade (0-3) fades the solid pads, wipe (0-7) shows the takeover in that many top-down bands of 8 rows, glitch on take.
  function drawView(fb, v) {
    fb.fill(0);
    if (v.take && v.wipe >= 0 && v.wipe < 7 && !(v.wipeOut >= 0)) {
      // Takeover wiping in over a playing beat: the top `wipe` bands (one 8-row page each) show it, the rest still shows the grid.
      var g = new Uint8Array(W * H), t = new Uint8Array(W * H);
      drawBody(g, v, false); drawBody(t, v, true);
      var cut = v.wipe * 8;
      for (var i = 0; i < W * H; i++) fb[i] = (i < cut * W || i >= 56 * W) ? (i >= 56 * W ? g[i] : t[i]) : g[i];
      return;
    }
    if (v.take && v.wipeOut >= 0 && v.wipeOut < 7) {
      // Takeover wiping out: the top `wipeOut` bands already show the grid again.
      var g2 = new Uint8Array(W * H), t2 = new Uint8Array(W * H);
      drawBody(g2, v, false); drawBody(t2, v, true);
      var cut2 = v.wipeOut * 8;
      for (var j = 0; j < W * H; j++) fb[j] = (j < cut2 * W || j >= 56 * W) ? g2[j] : t2[j];
      return;
    }
    drawBody(fb, v, !!v.take);
  }
  function drawBody(fb, v, takeover) {
    for (var k = 0; k < 16; k++) rowCellAt(fb, k, v.row[k]);
    if (takeover) { drawTake(fb, v.take, v.take.glitch ? 2 : 0); if (v.take.glitch) for (var gx = 0; gx < 128; gx++) xr(fb, gx, 15); return; }
    for (var n = 0; n < 16; n++) { var p = padXY(n); padTileAt(fb, p[0], p[1], v.grid.charAt(n), v.fade || 0); }
    var lab = v.label;
    if (lab && lab[0]) {
      var text = String(lab[0]).slice(0, 6), inv = lab[1] === 'inv';
      if (inv) rect(fb, 0, 0, 36, 9, 1);     // an inverted label is always a 36x9 tile, six columns wide
      for (var i = 0; i < text.length; i++) glyph(fb, text.charAt(i), i * 6, 1, 1, inv ? 0 : 1);
    }
    if (v.note) for (var q = 0; q < Math.min(6, v.note.length); q++) glyph(fb, v.note.charAt(q), q * 6, 11, 1, 1);
    if (v.marks && v.marks.shift) { rect(fb, 122, 0, 6, 9, 1); glyph(fb, 'S', 122, 1, 1, 0); }
    if (v.marks && v.marks.hook) glyph(fb, '!', 122, 11, 1, 1);
  }

  /* ---------- boot ---------- */
  var G3 = ['####.', '....#', '....#', '.###.', '....#', '....#', '####.'];
  var G1 = ['..#..', '.##..', '..#..', '..#..', '..#..', '..#..', '.###.'];
  var LOGO = [G3, G1, G3];
  var F35 = {
    M: ['#.#', '###', '###', '#.#', '#.#'], A: ['.#.', '#.#', '###', '#.#', '#.#'],
    K: ['#.#', '#.#', '##.', '#.#', '#.#'], E: ['###', '#..', '##.', '#..', '###'],
    B: ['##.', '#.#', '##.', '#.#', '##.'], T: ['###', '.#.', '.#.', '.#.', '.#.'],
    ' ': ['...', '...', '...', '...', '...']
  };
  function rng(seed) {
    var s = (seed >>> 0) || 1;
    return function () { s ^= s << 13; s >>>= 0; s ^= s >>> 17; s ^= s << 5; s >>>= 0; return s / 4294967296; };
  }
  function ease(x) { x = Math.max(0, Math.min(1, x)); return 1 - Math.pow(1 - x, 3); }
  function drawMarkBox(fb, v) {
    rect(fb, 4, 12, 2, 27, v);
    rect(fb, 122, 12, 2, 27, v);
    for (var yi = 0; yi < 2; yi++) {
      var y = yi === 0 ? 12 : 37;
      rect(fb, 4, y, 8, 2, v);
      rect(fb, 44, y, 4, 2, v);
      rect(fb, 80, y, 4, 2, v);
      rect(fb, 116, y, 8, 2, v);
    }
  }
  function drawLogo(fb, x0, y0, s, opt) {
    opt = opt || {};
    drawMarkBox(fb, opt.v == null ? 1 : opt.v);
    for (var gI = 0; gI < 3; gI++) {
      var gx = x0 + gI * 6 * s;
      for (var r = 0; r < 7; r++) for (var c = 0; c < 5; c++) {
        if (LOGO[gI][r].charAt(c) !== '#') continue;
        for (var yy = 0; yy < s; yy++) {
          var Y = y0 + r * s + yy, dx = opt.shift ? opt.shift(Y) : 0;
          for (var xx = 0; xx < s; xx++) px(fb, gx + c * s + xx + dx, Y, opt.v == null ? 1 : opt.v);
        }
      }
    }
  }
  function text35(fb, str, x0, y0, mask) {
    for (var i = 0; i < str.length; i++) {
      var gl = F35[str.charAt(i)] || F35[' '];
      for (var r = 0; r < 5; r++) for (var c = 0; c < 3; c++) {
        var X = x0 + i * 4 + c, Y = y0 + r;
        if (gl[r].charAt(c) === '#' && (!mask || mask(X, Y))) px(fb, X, Y, 1);
      }
    }
  }
  // Port of animD() from "Boot Screen v2": 0-1450 ms.
  function animD(fb, t) {
    var f = Math.floor(t / 40);
    if (t < 800) {
      var r = rng(f * 7919 + 1), dens = 0.14 * (1 - t / 800);
      for (var i = 0; i < W * 50; i++) if (r() < dens) fb[i] = 1;
      var idx = Math.floor(t / 50);
      for (var k = 0; k < 16; k++) {
        var x = 1 + k * 8;
        if (k < idx) rectO(fb, x, 56, 6, 6);
        else if (k === idx) rect(fb, x, 56, 6, 6, 1);
        else rect(fb, x, 61, 6, 1, 1);
      }
      if (idx % 4 === 0 && t % 50 < 25) { rectO(fb, 0, 0, W, 54); rectO(fb, 1, 1, W - 2, 52); }
      return;
    }
    var u = t - 800;
    if (u < 30) { rect(fb, 0, 0, W, H, 1); drawLogo(fb, 13, 5, 6, { v: 0 }); return; }
    var kk = Math.max(0, 1 - (u - 30) / 350), tear = u > 440 && u < 500;
    drawLogo(fb, 13, 5, 6, {
      shift: function (Y) {
        if (tear && Y >= 20 && Y < 28) return 4;
        var vv = rng((Y >> 2) * 977 + f * 13 + 3)();
        return Math.round((vv * 2 - 1) * 22 * kk);
      }
    });
    if (u < 300) { var yl = 5 + Math.floor(u * 0.16) % 46; for (var xs = 0; xs < W; xs++) xr(fb, xs, yl); }
    if (u < 220) {
      var p = ease(u / 220), h = Math.max(1, Math.round(6 - 5 * p)), y = Math.round(56 - 5 * p), w = 6 + Math.round(2 * p);
      for (var q = 0; q < 16; q++) rect(fb, 1 + q * 8, y, w, h, 1);
    } else {
      rect(fb, 1, 51, 126, 1, 1);
    }
    if (u > 400) {
      var level = Math.min(16, Math.floor((u - 400) / 250 * 17));
      text35(fb, 'MAKE A BEAT', 42, 56, function (X, Y) { return BAYER[Y & 3][X & 3] < level; });
    }
  }

  function lvl(p) { p = Math.max(0, Math.min(1, p)); return Math.round(p * 4) * 4; }

  // The team card: logo (placeholder) with text under it, or big text alone.
  function drawCard(fb, card) {
    var text = String(card.text).slice(0, 10), len = text.length, s, x;
    if (card.logo) {
      rectO(fb, 48, 0, 32, 32);
      for (var j = 1; j < 31; j++) for (var i = 1; i < 31; i++) if ((i + j) % 6 === 0) px(fb, 48 + i, j, 1);
      rect(fb, 51, 11, 26, 10, 0);
      t57(fb, 'LOGO', 52, 11, false);
      x = Math.round((128 - len * 12) / 2);
      t57b(fb, text, x, 34, 2, 1);
    } else {
      s = len <= 7 ? 3 : 2;
      x = Math.round((128 - len * 6 * s) / 2);
      t57b(fb, text, x, len <= 7 ? 15 : 18, s, 1);
    }
  }

  var SA = new Uint8Array(W * H), SB = new Uint8Array(W * H);
  function copyRows(src, dst, y0, y1) { for (var i = y0 * W; i < y1 * W; i++) dst[i] = src[i]; }

  // The whole boot: animation, optional team card, hand-off to the play screen. home(fb, glitch) draws that screen.
  function bootFrame(fb, t, card, home) {
    fb.fill(0);
    if (t < 2000) { animD(fb, Math.min(t, 1450)); return; }
    SA.fill(0); animD(SA, 1450);
    var dropStart = card ? 3800 : 2200, play = dropStart + 190, l;
    if (t < 2200) {
      copyRows(SA, fb, 0, H);
      l = lvl((t - 2000) / 200);
      dither(fb, 0, 0, W, 51, l);
      if (!card) dither(fb, 0, 52, W, 12, l);
      return;
    }
    if (card && t < dropStart) {
      copyRows(SA, fb, 51, H);
      SB.fill(0); drawCard(SB, card);
      l = t < 2400 ? lvl(1 - (t - 2200) / 200) : (t < 3600 ? 0 : lvl((t - 3600) / 200));
      dither(SB, 0, 0, W, 51, l);
      for (var i = 0; i < W * 51; i++) if (SB[i]) fb[i] = 1;
      if (t >= 3600) dither(fb, 0, 52, W, 12, l);
      return;
    }
    if (t < play) {
      var e = ease((t - dropStart) / 190), y = Math.round(51 + 12 * e), w = 6 + Math.round(2 * (1 - e));
      for (var d = 0; d < 16; d++) rect(fb, 1 + d * 8, y, w, 1, 1);
      return;
    }
    var dt = t - play;
    home(fb, dt < 50 ? 12 : (dt < 100 ? 8 : (dt < 150 ? 4 : 0)));
  }

  BOX.R = {
    W: W, H: H, GL: GL, PLAY: PLAY, STOP: STOP, REC: REC,
    px: px, xr: xr, rect: rect, rectO: rectO, t57: t57, t57b: t57b,
    padTileAt: padTileAt, rowCellAt: rowCellAt, padXY: padXY, drawView: drawView,
    animD: animD, bootFrame: bootFrame, drawCard: drawCard, dither: dither
  };
}());
