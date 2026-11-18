/* 313 Box screen renderer: F57 pixel type, map and strip tiles, the play screen, and the boot sequence.
   Everything draws into a 128x64 byte array (1 = lit). Mirrors docs/box-ux.md section B. */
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

  /* ---------- map tiles (art 7x7 inside 8x8) and strip tiles ---------- */
  function mapTileAt(fb, x, y, code) {
    switch (code) {
      case 'D': rect(fb, x + 2, y + 2, 3, 3, 1); break;
      case 'O': rectO(fb, x, y, 7, 7); break;
      case 'S': rect(fb, x, y, 7, 7, 1); break;
      case 'M': rectO(fb, x, y, 7, 7); rect(fb, x + 2, y + 2, 3, 3, 1); break;
      case 'H': rect(fb, x, y, 7, 7, 1); rect(fb, x + 2, y + 2, 3, 3, 0); break;
      case 'X': rectO(fb, x, y, 7, 7); for (var i = 1; i < 6; i++) { px(fb, x + i, y + i, 1); px(fb, x + i, y + 6 - i, 1); } break;
      case 'P': rectO(fb, x, y, 7, 7); for (var k = 1; k < 6; k++) { px(fb, x + 3, y + k, 1); px(fb, x + k, y + 3, 1); } break;
      default: break;
    }
  }
  function mapTile(fb, n, code) { mapTileAt(fb, 2 + 8 * (n % 4), 24 + 8 * (3 - Math.floor(n / 4)), code); }
  function stripTileAt(fb, x0, y0, o) {
    if (o.flash) { rect(fb, x0 + 1, y0, 6, 8, 1); return; }
    if (o.on) {
      for (var j = 3; j < 8; j++) for (var i = 0; i < 6; i++) if (!o.dim || ((i + j) & 1) === 0) px(fb, x0 + 1 + i, y0 + j, 1);
    } else {
      rect(fb, x0 + 1, y0 + 7, 6, 1, 1);
      if (o.beat) rect(fb, x0 + 1, y0 + 6, 6, 1, 1);
    }
    if (o.head) rect(fb, x0 + 1, y0, 6, 2, 1);
  }

  /* ---------- the play screen ---------- */
  function pad2L(n) { n = String(n); return n.length < 2 ? n + ' ' : n; }
  function pad3(n) { n = String(n); while (n.length < 3) n = ' ' + n; return n; }
  function statusText(v) {
    if (v.queue != null) return ('P' + v.pat + '>' + v.queue + ' ' + pad3(v.bpm)).slice(0, 10);
    return 'P' + pad2L(v.pat) + ' ' + pad3(v.bpm) + 'BPM';
  }
  var SHEET = ['PLAY=SAVE  LIVE=UNDO', 'STEP=CLEAR PATRN=COPY', 'MUTE=ALL ON PAD=PICK', 'SOUND/TEMPO=RESET', 'KNOBS PITCH LEVEL VOL'];
  var SHEET_Y = [16, 24, 32, 40, 48], SHEET_BAND = [0, 1, 1, 2, 2];
  var BAND_Y = [[9, 24], [24, 40], [40, 56]];

  function drawChip(fb, text, kind, dx) {
    text = String(text).slice(0, 7);
    if (kind === 'fill') {
      rect(fb, dx, 0, 46, 9, 1);
      for (var i = 0; i < text.length; i++) glyph(fb, text.charAt(i), 2 + dx + i * 6, 1, 1, 0);
    } else if (kind === 'outline') {
      rectO(fb, dx, 0, 46, 9);
      t57(fb, text, 2 + dx, 0, false);
    } else {
      t57(fb, text, 2 + dx, 0, false);
    }
  }

  function drawView(fb, v) {
    fb.fill(0);
    drawChip(fb, v.chip[0], v.chip[1], v.chipDx || 0);
    if (v.chipXor >= 0) for (var cx = 0; cx < 46; cx++) xr(fb, cx, v.chipXor);
    t57(fb, statusText(v), 48, 0, false);
    if (v.shift) t57(fb, 'S', 108, 0, true);
    if (v.hook) t57(fb, '!', 114, 0, false);
    if (v.transport === 'play') t57(fb, PLAY, 122, 0, false);
    else if (v.transport === 'playinv') t57(fb, PLAY, 122, 0, true);
    else if (v.transport === 'rec') t57(fb, REC, 122, 0, false);
    else t57(fb, STOP, 122, 0, false);

    var text = String(v.big).slice(0, 10);
    if (v.bigBar >= 0) {
      rectO(fb, 4, 9, 120, 14);
      t57b(fb, text, Math.round((128 - text.length * 12) / 2), 9, 2, 1);
      var fw = Math.round(118 * v.bigBar);
      for (var by = 10; by < 22; by++) for (var bx = 5; bx < 5 + fw; bx++) xr(fb, bx, by);
    } else if (v.bigInv) {
      rect(fb, 4, 9, 120, 14, 1);
      t57b(fb, text, 4, 9, 2, 0);
    } else {
      t57b(fb, text, 4 + (v.bigDx || 0), 9, 2, 1);
    }
    if (v.bigXor >= 0) for (var gx = 4; gx < 124; gx++) xr(fb, gx, v.bigXor);
    rect(fb, 0, 23, 128, 1, 1);

    for (var n = 0; n < 16; n++) mapTile(fb, n, v.map.charAt(n));
    for (var li = 0; li < 4; li++) t57(fb, v.lines[li] || '', 40, 24 + 8 * li, false);
    for (var s = 0; s < 16; s++) {
      stripTileAt(fb, 8 * s, 56, {
        on: v.steps.indexOf(s) >= 0, beat: s % 4 === 0, dim: v.dim,
        head: v.head === s, flash: v.flash === s
      });
    }
    if (v.bands) {
      for (var b = 0; b < 3; b++) {
        if (!v.bands[b]) continue;
        rect(fb, 0, BAND_Y[b][0], 128, BAND_Y[b][1] - BAND_Y[b][0], 0);
      }
      for (var l = 0; l < 5; l++) if (v.bands[SHEET_BAND[l]]) t57(fb, SHEET[l], 1, SHEET_Y[l], false);
    }
  }

  /* ---------- boot ---------- */
  var BAYER = [[0, 8, 2, 10], [12, 4, 14, 6], [3, 11, 1, 9], [15, 7, 13, 5]];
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
  function drawLogo(fb, x0, y0, s, opt) {
    opt = opt || {};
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

  // Hide the pixels of an area whose Bayer value is below `level` (0..16 in steps of 4: the 5 overlay tiles).
  function dither(fb, x, y, w, h, level) {
    for (var j = 0; j < h; j++) for (var i = 0; i < w; i++) if (BAYER[(y + j) & 3][(x + i) & 3] < level) px(fb, x + i, y + j, 0);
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
    home(fb, dt < 50 ? 3 : (dt < 100 ? 1 : 0));
  }

  BOX.R = {
    W: W, H: H, GL: GL, PLAY: PLAY, STOP: STOP, REC: REC,
    px: px, xr: xr, rect: rect, rectO: rectO, t57: t57, t57b: t57b,
    mapTileAt: mapTileAt, stripTileAt: stripTileAt, drawView: drawView,
    animD: animD, bootFrame: bootFrame, drawCard: drawCard, dither: dither
  };
}());
