/* 313 Box screen states: every state from docs/box-ux.md B10, as drawable tiles.
   Each tile: { id, title, note, loop (ms, 0 = still), t (still time), draw(fb, t) }.
   A view is the contract in docs/box-ux.md B3: label, note, marks, grid, row, take (plus mock-only fade, wipe, wipeOut). */
(function () {
  'use strict';
  var BOX = (window.BOX = window.BOX || {});
  function R() { return BOX.R; }

  var NAMES = ['KICK', 'SNARE', 'HAT CLOSED', 'HAT OPEN', 'CLAP', 'TOM LOW', 'TOM MID', 'TOM HIGH', 'RIM', 'CLAVE', 'COWBELL', 'CYMBAL', 'CONGA LOW', 'CONGA MID', 'CONGA HIGH', 'MARACAS'];
  // The demo pattern at 120 BPM (one step is 125 ms): kick pad 1, snare pad 2, hat pad 3, clap pad 5.
  var PAT = { 0: [0, 7, 10], 1: [4, 12], 2: [0, 2, 4, 6, 8, 10, 12, 14], 4: [12] };
  var STEP_MS = 125;
  var BAND_MS = 12;        // one takeover band per send; the box sends them back to back between steps
  function hitsAt(step) { var o = []; for (var p in PAT) if (PAT[p].indexOf(step) >= 0) o.push(+p); return o; }
  function anyAt(step) { return hitsAt(step).length > 0; }

  // Row flags: ON where any sound in the pattern plays, HEAD on the playhead (only while playing).
  function rowFlags(head) {
    var r = [];
    for (var k = 0; k < 16; k++) r.push((anyAt(k) ? 1 : 0) | (k === head ? 4 : 0));
    return r;
  }
  // Home grid: D has a sound, B empty, M selected, X muted, S hit now.
  function homeGrid(sel, hit, muted) {
    var s = '';
    for (var n = 0; n < 16; n++) {
      var c = NAMES[n] === '' ? 'B' : 'D';
      if (muted && muted.indexOf(n) >= 0) c = 'X';
      else if (n === sel && NAMES[n]) c = 'M';
      if (hit && hit.indexOf(n) >= 0) c = 'S';
      s += c;
    }
    return s;
  }
  function soundGrid(sel) { var s = ''; for (var n = 0; n < 16; n++) s += n === sel ? 'S' : (NAMES[n] === '' ? 'B' : 'O'); return s; }
  function patGrid(cur, count, chain) {
    var s = '';
    for (var n = 0; n < 16; n++) {
      if (n < count) s += chain && chain.length ? (n === cur ? 'H' : (chain.indexOf(n + 1) >= 0 ? 'S' : 'O')) : (n === cur ? 'S' : 'O');
      else s += n === count && count < 16 ? 'P' : 'B';
    }
    return s;
  }
  function tempoGrid(count) { var s = ''; for (var n = 0; n < 16; n++) s += n < 4 ? (n < count ? 'S' : 'O') : 'B'; return s; }
  function stepGrid(steps, head) {
    var s = '';
    for (var n = 0; n < 16; n++) { var on = steps.indexOf(n) >= 0; s += head === n ? (on ? 'H' : 'C') : (on ? 'S' : 'O'); }
    return s;
  }
  function muteGrid(muted) { var s = ''; for (var n = 0; n < 16; n++) s += NAMES[n] === '' ? 'B' : (muted.indexOf(n) >= 0 ? 'X' : 'O'); return s; }

  function V(o) {
    var v = { label: ['', 'plain'], note: '', marks: { shift: false, hook: false }, grid: homeGrid(0, null, null), row: rowFlags(-1), take: null, fade: 0 };
    for (var k in o) v[k] = o[k];
    return v;
  }
  function TK(label, value, o) {
    var t = { label: label, value: value, arrow: '', style: 'plain', bar: null, glitch: false };
    for (var k in (o || {})) t[k] = o[k];
    return t;
  }
  function show(fb, v) { R().drawView(fb, v); }

  // HOME playing at 120 BPM. fade 0 = just hit (solid), 1 to 3 = Bayer 4, 8, 12 as the step runs out.
  function playingHome(t, o) {
    var step = Math.floor(t / STEP_MS) % 16, inStep = t % STEP_MS;
    var v = V({ grid: homeGrid(0, hitsAt(step), null), row: rowFlags(step), fade: Math.min(3, Math.floor(inStep / (STEP_MS / 4))) });
    for (var k in (o || {})) v[k] = o[k];
    return v;
  }
  function homeAt(step, fade, o) {
    var v = V({ grid: homeGrid(0, hitsAt(step), null), row: rowFlags(step), fade: fade });
    for (var k in (o || {})) v[k] = o[k];
    return v;
  }

  var CARD_LOGO = { logo: true, text: 'BEATLAB' }, CARD_TEXT = { logo: false, text: 'BEATLAB' };
  // The hand-off draws the home screen, then dithers the grid in above the step row. level 12 is the sparsest.
  function homeBoot(fb, level) {
    show(fb, V({}));
    if (level) R().dither(fb, 0, 0, 128, 56, level);
  }

  function T(id, title, note, loop, draw, t) { return { id: id, title: title, note: note, loop: loop, draw: draw, t: t || 0, tag: loop ? 'LOOP ' + (loop / 1000).toFixed(1) + ' S' : 'STILL' }; }
  function view(id, title, note, v) { return T(id, title, note, 0, function (fb) { show(fb, typeof v === 'function' ? v() : v); }); }
  function boot(id, ms, note) { return T(id, 'Boot, ' + ms + ' ms', note, 0, function (fb) { R().animD(fb, ms); }); }
  function cardStill(id, title, note, card, ms) { return T(id, title, note, 0, function (fb) { R().bootFrame(fb, ms, card, homeBoot); }); }

  var groups = [];
  function grp(title, blurb, tiles) { groups.push({ title: title, blurb: blurb, tiles: tiles }); }

  /* 1-3 boot, card, hand-off */
  grp('Boot, team card and hand-off', 'The approved boot animation and team card, unchanged. The hand-off now lands as the step row, and the pad grid dithers in above it.', [
    boot('1a', 0, 'Step 1 lights over thick static.'),
    boot('1b', 400, 'Eight steps in. Every fourth step flashes the frame.'),
    boot('1c', 800, 'One white frame with 313 cut out of it.'),
    boot('1d', 900, '313 slams in, rows sliding into line, a scanline rolling down.'),
    boot('1e', 1020, 'The step row has squashed into the rule.'),
    boot('1f', 1450, 'MAKE A BEAT is dithered in. Holds until 2.0 s.'),
    T('1g', 'Boot with a team card', 'Full run: boot, card, hand-off. Ready at about 4.2 s.', 5200, function (fb, t) { R().bootFrame(fb, t, CARD_LOGO, homeBoot); }),
    T('1h', 'Boot with no card', 'boot_text is empty or 313 READY and no logo. Hand-off starts at 2.0 s, ready at about 2.7 s.', 3600, function (fb, t) { R().bootFrame(fb, t, null, homeBoot); }),
    cardStill('2a', 'Team card with logo', 'Logo at x48, y0 (placeholder shown). Team text in the big type, centred at y34.', CARD_LOGO, 3000),
    cardStill('2b', 'Team card, text only', 'Up to 7 characters at scale 3. Longer text drops to scale 2.', CARD_TEXT, 3000),
    cardStill('3a', 'Hand-off, mid-dither', 'Card and tagline dither out over 200 ms. The rule stays.', CARD_LOGO, 3700),
    cardStill('3b', 'Hand-off, mid-drop', 'The rule drops and splits into 16 cells. They become the step row.', CARD_LOGO, 3900),
    cardStill('3c', 'Hand-off, grid dithering in', 'The pad grid appears above the step row in four frames of 50 ms.', CARD_LOGO, 4040)
  ]);

  /* 4-5 home */
  grp('Home', 'The default screen shows the beat and nothing else. A dot is a pad with a sound, an outline is the picked pad. A hit goes solid, then fades out within its step.', [
    view('4a', 'HOME, stopped', 'No label, no text. The step row shows where the pattern has hits. No playhead while stopped.', function () { return V({}); }),
    T('5a', 'HOME, playing', '120 BPM, one step every 125 ms. Pads hit solid and fade out. The playhead is a solid cell in the step row.', 2000, function (fb, t) { show(fb, playingHome(t)); }),
    view('5b', 'Playhead on a hit step', 'Step 8 has a kick. The cell is solid, and so is pad 1.', function () { return homeAt(7, 0); }),
    view('5c', 'Playhead on an empty step', 'Step 6 has nothing. Only the playhead moves.', function () { return homeAt(5, 0); }),
    view('5d', 'Hit, fade 0', 'Kick, closed hat on step 1. Solid for the start of the step.', function () { return homeAt(0, 0); }),
    view('5e', 'Hit, fade 1', 'Bayer level 4.', function () { return homeAt(0, 1); }),
    view('5f', 'Hit, fade 2', 'Bayer level 8.', function () { return homeAt(0, 2); }),
    view('5g', 'Hit, fade 3', 'Bayer level 12. Fade frames are the first thing dropped under budget.', function () { return homeAt(0, 3); })
  ]);

  /* 6-10 modes */
  var sn = PAT[1];
  grp('Mode keys', 'The label is the mode. Latched is an inverted tile, held is plain text. The grid changes meaning. A tap reply is a six-character note under the label.', [
    view('6a', 'SOUND, latched', 'Pad 2 picked. Solid is picked, outline is a sound.', function () { return V({ label: ['SOUND', 'inv'], grid: soundGrid(1), row: rowFlags(-1) }); }),
    view('6b', 'SOUND, held', 'Same screen with plain text. The note under the label shows the picked name.', function () { return V({ label: ['SOUND', 'plain'], note: 'SNARE', grid: soundGrid(1) }); }),
    view('7a', 'PATTERN, latched', 'Pattern 2 is current. The plus is the next free pattern.', function () { return V({ label: ['PAT 2', 'inv'], grid: patGrid(1, 3) }); }),
    view('7b', 'PATTERN, held', 'Plain label, same pads.', function () { return V({ label: ['PAT 2', 'plain'], grid: patGrid(1, 3) }); }),
    view('7c', 'PATTERN, chain on', 'Chained patterns are solid. The current one has a hole.', function () { return V({ label: ['PAT 3', 'inv'], grid: patGrid(2, 3, [1, 3]) }); }),
    view('7d', 'NEW P4', 'The plus pad was tapped. Note line, 1.0 s.', function () { return V({ label: ['PAT 4', 'inv'], note: 'NEW P4', grid: patGrid(3, 4) }); }),
    view('7e', 'NO P9', 'A pad past the plus is refused. Note line, 1.0 s.', function () { return V({ label: ['PAT 2', 'inv'], note: 'NO P9', grid: patGrid(1, 3) }); }),
    T('7f', 'Pattern queued while playing', 'The waiting pad blinks until the bar ends.', 2000, function (fb, t) {
      var step = Math.floor(t / STEP_MS) % 16, blink = Math.floor(t / 250) % 2 === 0;
      var g = patGrid(0, 3).split(''); g[2] = blink ? 'S' : 'O';
      show(fb, V({ label: ['PAT 1', 'inv'], grid: g.join(''), row: rowFlags(step) }));
    }),
    view('8a', 'TEMPO, latched', 'Stopped. The bottom row counts your taps so far. The label is the BPM.', function () { return V({ label: ['120BPM', 'inv'], grid: tempoGrid(2) }); }),
    view('8b', 'TAP 2', 'Tap reply in the note line.', function () { return V({ label: ['120BPM', 'inv'], note: 'TAP 2', grid: tempoGrid(2) }); }),
    T('8c', 'TEMPO, playing', 'The bottom row is a quarter-note counter. Solid is the current beat.', 2000, function (fb, t) {
      var step = Math.floor(t / STEP_MS) % 16;
      show(fb, V({ label: ['120BPM', 'inv'], grid: tempoGrid(Math.floor(step / 4) + 1), row: rowFlags(step) }));
    }),
    view('9a', 'STEP, latched', 'Pads are the 16 steps of the picked sound. Pad 1 is step 1, bottom left.', function () { return V({ label: ['STEP', 'inv'], grid: stepGrid(PAT[0], -1) }); }),
    view('9b', 'STEP, held', 'Plain label, same pads.', function () { return V({ label: ['STEP', 'plain'], grid: stepGrid(PAT[0], -1) }); }),
    T('9c', 'STEP, playing', 'The playhead walks the grid: a hole on an on step, a centre dot on an off step.', 2000, function (fb, t) {
      var step = Math.floor(t / STEP_MS) % 16;
      show(fb, V({ label: ['STEP', 'inv'], grid: stepGrid(PAT[0], step), row: rowFlags(step) }));
    }),
    view('10a', 'MUTE, latched', 'Kick and tom mid are muted.', function () { return V({ label: ['MUTE', 'inv'], grid: muteGrid([0, 6]) }); }),
    view('10b', 'MUTE, held', 'Plain label.', function () { return V({ label: ['MUTE', 'plain'], grid: muteGrid([0, 6]) }); }),
    view('10c', 'OFF', 'Kick was just muted. Note line.', function () { return V({ label: ['MUTE', 'inv'], note: 'OFF', grid: muteGrid([0, 6]) }); })
  ]);

  /* 11 shift */
  grp('SHIFT', 'SHIFT is a small inverted S in the right strip. The on-box help sheet is gone. Its list lives in the app.', [
    view('11a', 'SHIFT held', 'Inverted S mark. The label stays empty on home.', function () { return V({ marks: { shift: true, hook: false } }); }),
    view('11b', 'SHIFT inside STEP', 'Mode and SHIFT show together.', function () { return V({ label: ['STEP', 'inv'], marks: { shift: true, hook: false }, grid: stepGrid(PAT[0], -1) }); })
  ]);

  /* 12 live */
  grp('LIVE', 'Hold LIVE and pads play and record on the nearest step.', [
    view('12a', 'LIVE, stopped', 'The beat has to be playing to record.', function () { return V({ label: ['LIVE', 'plain'] }); }),
    view('12b', 'LIVE, recording', 'Inverted REC. The pad you hit is solid, and so is its step.', function () { return V({ label: ['REC', 'inv'], grid: homeGrid(1, [1], null), row: rowFlags(8) }); }),
    view('12c', '+6 HITS', 'After letting go of LIVE. Takeover.', function () { return V({ take: TK('', '+6 HITS'), row: rowFlags(3) }); })
  ]);

  /* 13 knobs */
  grp('Knobs', 'A knob turn takes over the screen until 1.0 s after the last move. An uncaught knob shows an arrow.', [
    view('13a', 'Knob caught', 'TONE has reached the setting and now applies.', function () { return V({ take: TK('TONE', '1800HZ') }); }),
    view('13b', 'Knob not caught', 'DECAY is parked below the setting. The arrow points the way up.', function () { return V({ take: TK('DECAY', '350MS', { arrow: '>' }) }); }),
    view('13c', 'Knob not caught, other way', 'The arrow points down.', function () { return V({ take: TK('DECAY', '90MS', { arrow: '<' }) }); }),
    view('13d', 'TONE OFF', 'Knob all the way up turns the tone filter off.', function () { return V({ take: TK('TONE', 'OFF') }); }),
    view('13e', 'PITCH +3', 'SHIFT and TONE bend the picked sound.', function () { return V({ take: TK('PITCH', '+3') }); }),
    T('13f', 'Takeover over a playing beat', 'In and out as a top-down wipe in seven one-page bands, about 12 ms apart. The step row keeps moving.', 4000, function (fb, t) {
      var step = Math.floor(t / STEP_MS) % 16, row = rowFlags(step), base = { row: row, grid: homeGrid(0, hitsAt(step), null), fade: Math.min(3, Math.floor((t % STEP_MS) / (STEP_MS / 4))) };
      var tk = TK('TONE', t < 1500 ? '1800HZ' : '2400HZ');
      var v = V(base);
      if (t < 500) { show(fb, v); return; }
      v.take = tk;
      if (t < 584) { v.wipe = Math.floor((t - 500) / BAND_MS); show(fb, v); return; }
      if (t < 3000) { show(fb, v); return; }
      if (t < 3084) { v.wipeOut = Math.floor((t - 3000) / BAND_MS); show(fb, v); return; }
      v.take = null; show(fb, v);
    })
  ]);

  /* 14-15 save and errors */
  grp('Save and errors', 'Save is SHIFT and PLAY held half a second. Errors are an inverted band. A paused hook shows a ! mark on the grid screen once the error is gone.', [
    T('14a', 'Save: hold, then SAVED', 'The bar fills over 500 ms. SAVED lands with one glitch frame.', 2200, function (fb, t) {
      if (t < 500) show(fb, V({ take: TK('SAVE', '', { bar: t / 500 }) }));
      else show(fb, V({ take: TK('', 'SAVED', { glitch: t < 550 }) }));
    }),
    view('14b', 'SAVED, glitch frame', 'The text shifts 2 px and an XOR scanline crosses the screen, for one refresh.', function () { return V({ take: TK('', 'SAVED', { glitch: true }) }); }),
    view('14c', 'NO SAVE', 'Error, inverted, 2.5 s.', function () { return V({ take: TK('', 'NO SAVE', { style: 'inv' }) }); }),
    view('15a', 'ERR L12', 'Team code error with the line number.', function () { return V({ take: TK('', 'ERR L12', { style: 'inv' }) }); }),
    view('15b', 'Hook paused', 'After the error goes, the grid returns with a ! in the right strip.', function () { return V({ marks: { shift: false, hook: true } }); })
  ]);

  /* 16 demo */
  grp('Demo lock', 'Only pads and PLAY work. Team code keeps running.', [
    view('16a', 'DEMO, idle', 'The label says the lock is on.', function () { return V({ label: ['DEMO', 'plain'] }); }),
    view('16b', 'LOCKED', 'A blocked key or knob. Takeover, 1.5 s.', function () { return V({ take: TK('', 'LOCKED') }); })
  ]);

  /* 17-18 messages */
  grp('Messages', 'Every message is a takeover with a short value. Text is cut to 10 characters. Six characters or fewer use the big size.', [
    view('17a', 'Gesture: tempo', 'A swipe changed the BPM.', function () { return V({ take: TK('', '125 BPM') }); }),
    view('17b', 'Gesture: pattern', 'Swipe to the next pattern.', function () { return V({ take: TK('', 'PAT 2') }); }),
    view('17c', 'Gesture: new beat', 'Shake. Undoable.', function () { return V({ take: TK('', 'NEW BEAT') }); }),
    view('17d', 'Gesture: cleared', 'Hard shake. Undoable.', function () { return V({ take: TK('', 'CLEARED') }); }),
    view('18a', 'UNDO', 'SHIFT and LIVE.', function () { return V({ take: TK('', 'UNDO') }); }),
    view('18b', 'REDO', 'Press it again.', function () { return V({ take: TK('', 'REDO') }); }),
    view('18c', 'NO UNDO', 'Nothing to undo yet.', function () { return V({ take: TK('', 'NO UNDO') }); }),
    view('18d', 'RESET KICK', 'SHIFT and SOUND. Ten characters use the smaller size.', function () { return V({ take: TK('', 'RESET KICK') }); }),
    view('18e', 'RESET 120', 'SHIFT and TEMPO.', function () { return V({ take: TK('', 'RESET 120') }); })
  ]);

  /* 19 mic */
  grp('Mic', 'Recording a sound from the mic.', [
    view('19a', 'MIC, recording', 'The label field says MIC above the message.', function () { return V({ take: TK('MIC', 'RECORD 2S') }); }),
    view('19b', 'GOT CLIP', 'Back to home with a confirm message.', function () { return V({ take: TK('', 'GOT CLIP') }); }),
    view('19c', 'NO SOUND', 'Nothing came in. Error, inverted.', function () { return V({ take: TK('', 'NO SOUND', { style: 'inv' }) }); })
  ]);

  /* 20 team text */
  grp('Team text', 'Anything a student prints with box.screen.text or box.screen.number is a takeover with no label.', [
    view('20a', 'Team text: DROP!', 'For the seconds the team asks for. Queued one deep behind an error.', function () { return V({ take: TK('', 'DROP!'), row: rowFlags(6) }); }),
    view('20b', 'on_start text', 'Shown right after the hand-off, so the boot never overwrites it.', function () { return V({ take: TK('', 'MY BEAT!') }); })
  ]);

  /* 21 reference */
  grp('Reference: type and tiles', 'The pixel type and tile art the screens are made of. Review these first.', [
    T('21a', 'F57 type, scale 1', 'A to Z, 0 to 9, punctuation in 6x8 tiles. Used for labels, notes and marks.', 0, function (fb) {
      var r = R();
      r.t57(fb, 'ABCDEFGHIJKLMNOPQRSTU', 1, 1, false);
      r.t57(fb, 'VWXYZ0123456789', 1, 9, false);
      r.t57(fb, ' +-%>:<./!?#=', 1, 17, false);
      r.t57(fb, 'SOUND PAT 2 120BPM', 1, 25, false);
      r.t57(fb, 'STEP MUTE LIVE REC', 1, 33, false);
      r.t57(fb, 'S', 1, 41, true);
      r.t57(fb, 'SOUND ', 13, 41, true);
    }),
    T('21b', 'F57B type, scale 3 and 2', 'Takeover values: scale 3 up to 6 characters (5 with an arrow), scale 2 up to 10.', 0, function (fb) {
      var r = R();
      r.t57b(fb, 'BEATLAB', 1, 1, 3, 1);
      r.t57b(fb, 'HAT CLOSED', 4, 28, 2, 1);
      r.t57b(fb, '2400', 4, 44, 2, 1);
    }),
    T('21c', 'Pad tiles', 'Each tile is 12x12. Dot, outline, solid, picked, hole, centre, muted and plus.', 0, function (fb) {
      var r = R(), codes = 'DOSMHCXP';
      for (var i = 0; i < 8; i++) {
        var x = 4 + (i % 4) * 30, y = 6 + Math.floor(i / 4) * 24;
        r.padTileAt(fb, x, y, codes.charAt(i), 0);
        r.t57(fb, codes.charAt(i), x + 14, y + 2, false);
      }
      r.padTileAt(fb, 4, 54 - 5, 'D', 0);
    }),
    T('21d', 'Step row cells', 'The splash step art at y58: a playhead, a step with hits, an empty step.', 0, function (fb) {
      var r = R();
      r.rowCellAt(fb, 0, 4); r.rowCellAt(fb, 1, 1); r.rowCellAt(fb, 2, 0);
      r.t57(fb, 'HEAD', 1, 40, false); r.t57(fb, 'HIT', 40, 40, false); r.t57(fb, 'EMPTY', 70, 40, false);
    })
  ]);

  BOX.groups = groups;
}());
