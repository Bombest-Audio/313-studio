/* 313 Box screen states: every state from docs/box-ux.md B10, as drawable tiles.
   Each tile: { id, title, note, loop (ms, 0 = still), t (still time), draw(fb, t) }. */
(function () {
  'use strict';
  var BOX = (window.BOX = window.BOX || {});
  function R() { return BOX.R; }

  function padR(s, n) { s = String(s); while (s.length < n) s += ' '; return s.slice(0, n); }
  function padL(s, n) { s = String(s); while (s.length < n) s = ' ' + s; return s.slice(0, n); }
  // Knob line: LABEL(5) value(8, right-aligned) arrow(1).
  function kl(label, value, arrow) { return padR(label, 5) + padL(value, 8) + (arrow || ' '); }

  var NAMES = ['KICK', 'SNARE', 'HAT CLOSED', 'HAT OPEN', 'CLAP', 'TOM LOW', 'TOM HIGH', 'COWBELL', 'RIM', 'CLAVE', 'SHAKER', 'CRASH', 'CONGA LOW', 'CONGA HIGH', '', ''];
  var PAT = { 0: [0, 3, 8, 10], 1: [4, 12], 2: [0, 2, 4, 6, 8, 10, 12, 14], 3: [15], 4: [12] };
  var EXIT_L = 'TAP AGAIN=EXIT', EXIT_H = 'LET GO = BACK';
  var K_TONE = kl('TONE', '2400HZ'), K_DECAY = kl('DECAY', '350MS');
  var HOME_LINES = ['PADS PLAY', K_TONE, K_DECAY, kl('ECHO', '0%')];
  var SHIFT_LINES = ['SHIFT=2ND JOB', kl('PITCH', '+0'), kl('LEVEL', '90%'), kl('VOL', '60%')];

  function V(o) {
    var v = {
      chip: ['HOME', 'plain'], pat: 1, bpm: 120, queue: null, shift: false, hook: false, transport: 'stop',
      big: 'KICK', bigInv: false, bigDx: 0, bigXor: -1, bigBar: -1,
      lines: HOME_LINES, map: '', steps: PAT[0], head: -1, flash: -1, dim: false, bands: null, chipDx: 0, chipXor: -1
    };
    for (var k in o) v[k] = o[k];
    if (!v.map) v.map = mapStr(0, null, null);
    return v;
  }
  // HOME map: OUTLINE has a sound, DOT empty, MARK selected, MUTED muted, SOLID firing.
  function mapStr(sel, flash, muted) {
    var s = '';
    for (var n = 0; n < 16; n++) {
      var c = NAMES[n] === '' ? 'D' : 'O';
      if (muted && muted.indexOf(n) >= 0) c = 'X';
      else if (n === sel) c = 'M';
      if (flash && flash.indexOf(n) >= 0) c = 'S';
      s += c;
    }
    return s;
  }
  function soundMap(sel) {
    var s = '';
    for (var n = 0; n < 16; n++) s += n === sel ? 'S' : (NAMES[n] === '' ? 'D' : 'O');
    return s;
  }
  function stepMap(steps, head) {
    var s = '';
    for (var n = 0; n < 16; n++) {
      var on = steps.indexOf(n) >= 0, c = on ? 'S' : 'O';
      if (head === n) c = on ? 'H' : 'M';
      s += c;
    }
    return s;
  }
  function patMap(cur, count) {
    var s = '';
    for (var n = 0; n < 16; n++) s += n < count ? (n === cur ? 'S' : 'O') : (n === count ? 'P' : 'B');
    return s;
  }
  function tempoMap(count) {
    var s = '';
    for (var n = 0; n < 16; n++) s += n < 4 ? (n < count ? 'S' : 'O') : 'O';
    return s;
  }
  function show(fb, v) { R().drawView(fb, v); }

  // HOME playing at 120 BPM: one step is 125 ms.
  function homeAt(step) {
    var fl = [];
    for (var p in PAT) if (PAT[p].indexOf(step) >= 0) fl.push(+p);
    return V({ transport: step % 4 === 0 ? 'playinv' : 'play', head: step, map: mapStr(0, fl, null) });
  }
  function homeStopped(o) { return V(o || {}); }

  var CARD_LOGO = { logo: true, text: 'BEATLAB' }, CARD_TEXT = { logo: false, text: 'BEATLAB' };
  function homeBoot(fb, glitch) { show(fb, homeStopped({ chipDx: glitch, chipXor: glitch ? 4 : -1 })); }

  function T(id, title, note, loop, draw, t) { return { id: id, title: title, note: note, loop: loop, draw: draw, t: t || 0, tag: loop ? 'LOOP ' + (loop / 1000).toFixed(1) + ' S' : 'STILL' }; }
  function view(id, title, note, v) { return T(id, title, note, 0, function (fb) { show(fb, typeof v === 'function' ? v() : v); }); }
  function boot(id, ms, note) { return T(id, 'Boot, ' + ms + ' ms', note, 0, function (fb) { R().animD(fb, ms); }); }
  function cardStill(id, title, note, card, ms) { return T(id, title, note, 0, function (fb) { R().bootFrame(fb, ms, card, homeBoot); }); }

  var groups = [];
  function grp(title, blurb, tiles) { groups.push({ title: title, blurb: blurb, tiles: tiles }); }

  /* 1-3 boot, card, hand-off */
  grp('Boot, team card and hand-off', 'The approved boot animation, then the team card, then the screen drops into the play layout. Any pad or key skips straight to the play screen.', [
    boot('1a', 0, 'Step 1 lights over thick static.'),
    boot('1b', 400, 'Eight steps in. Every fourth step flashes the frame.'),
    boot('1c', 800, 'One white frame with 313 cut out of it.'),
    boot('1d', 900, '313 slams in, rows sliding into line, a scanline rolling down.'),
    boot('1e', 1020, 'The step row has squashed into the rule.'),
    boot('1f', 1450, 'MAKE A BEAT is dithered in. Holds until 2.0 s.'),
    T('1g', 'Boot with a team card', 'Full run: boot, card, hand-off. Ready at about 4.1 s. Chip glitches in on the last two frames.', 5200, function (fb, t) { R().bootFrame(fb, t, CARD_LOGO, homeBoot); }),
    T('1h', 'Boot with no card', 'boot_text is empty or 313 READY and no logo. Hand-off starts at 2.0 s, ready at about 2.5 s.', 3600, function (fb, t) { R().bootFrame(fb, t, null, homeBoot); }),
    cardStill('2a', 'Team card with logo', 'Logo at x48, y0 (placeholder shown). Team text in the big type, centred at y34.', CARD_LOGO, 3000),
    cardStill('2b', 'Team card, text only', 'Up to 7 characters at scale 3. Longer text drops to scale 2.', CARD_TEXT, 3000),
    cardStill('3a', 'Hand-off, mid-dither', 'Card and tagline dither out over 200 ms. The rule stays.', CARD_LOGO, 3700),
    cardStill('3b', 'Hand-off, mid-drop', 'The rule drops and splits into 16 dashes. They become the strip baseline.', CARD_LOGO, 3900)
  ]);

  /* 4-5 home */
  grp('Home', 'The default screen. Pads play sounds. The strip shows the picked sound in this pattern.', [
    view('4a', 'HOME, stopped', 'Plain HOME chip. Map: outline has a sound, dot is empty, mark is the picked pad.', function () { return homeStopped(); }),
    T('5a', 'HOME, playing', '120 BPM, one step every 125 ms. Pads fire as the beat hits them. Transport flips on beats.', 2000, function (fb, t) { show(fb, homeAt(Math.floor(t / 125) % 16)); }),
    view('5b', 'Head on a lit step', 'The playhead cap sits above a lit step.', function () { return homeAt(8); }),
    view('5c', 'Head on an unlit step', 'Same cap above an unlit step.', function () { return homeAt(5); }),
    view('5d', 'Map flash', 'Kick and closed hat fire on step 1. Their pads go solid for one step.', function () { return homeAt(0); }),
    view('5e', 'Downbeat pulse', 'On steps 1, 5, 9 and 13 the play icon inverts for one step.', function () { return homeAt(4); })
  ]);

  /* 6-10 modes */
  var sn = PAT[1];
  grp('Mode keys', 'Tap a mode key and the chip fills. Hold it and the chip is an outline. Same pads and lines either way, only the last line changes.', [
    view('6a', 'SOUND, latched', 'Pad 2 picked. Solid is picked, outline is a sound, dot is empty.', function () { return V({ chip: ['SOUND', 'fill'], big: 'SNARE', steps: sn, map: soundMap(1), lines: ['PAD = PICK', K_TONE, K_DECAY, EXIT_L] }); }),
    view('6b', 'SOUND, held', 'Same screen. Last line says how to leave.', function () { return V({ chip: ['SOUND', 'outline'], big: 'SNARE', steps: sn, map: soundMap(1), lines: ['PAD = PICK', K_TONE, K_DECAY, EXIT_H] }); }),
    view('7a', 'PATTERN, latched', 'Pattern 2 is current. The plus is the next free pattern.', function () { return V({ chip: ['PATTERN', 'fill'], pat: 2, big: 'PATTERN 2', map: patMap(1, 3), lines: ['PAD = PATTERN', K_TONE, K_DECAY, EXIT_L] }); }),
    view('7b', 'PATTERN, held', 'Outline chip, same pads.', function () { return V({ chip: ['PATTERN', 'outline'], pat: 2, big: 'PATTERN 2', map: patMap(1, 3), lines: ['PAD = PATTERN', K_TONE, K_DECAY, EXIT_H] }); }),
    view('7c', 'NO PAT 9', 'A pad past the plus is refused. Event toast, 1.0 s.', function () { return V({ chip: ['PATTERN', 'fill'], pat: 2, big: 'NO PAT 9', map: patMap(1, 3), lines: ['PAD = PATTERN', K_TONE, K_DECAY, EXIT_L] }); }),
    view('7d', 'CHAIN ON', 'Event toast in the big line.', function () { return V({ chip: ['PATTERN', 'fill'], pat: 2, big: 'CHAIN ON', map: patMap(1, 3), lines: ['PAD = PATTERN', K_TONE, K_DECAY, EXIT_L] }); }),
    T('7e', 'Pattern queued while playing', 'Header reads P1>3 until the bar ends. The waiting cell blinks. The BPM suffix drops to fit.', 2000, function (fb, t) {
      var step = Math.floor(t / 125) % 16, blink = Math.floor(t / 250) % 2 === 0;
      var m = patMap(0, 3).split(''); m[2] = blink ? 'S' : 'O';
      show(fb, V({ chip: ['PATTERN', 'fill'], queue: 3, transport: step % 4 === 0 ? 'playinv' : 'play', head: step, big: 'PATTERN 1', map: m.join(''), lines: ['PAD = PATTERN', K_TONE, K_DECAY, EXIT_L] }));
    }),
    view('8a', 'TEMPO, latched', 'Stopped. The bottom row counts your taps so far. Knob lines are BPM and swing.', function () { return V({ chip: ['TEMPO', 'fill'], big: '120 BPM', map: tempoMap(2), lines: ['TAP IN TIME', kl('BPM', '120'), kl('SWING', '0%'), EXIT_L] }); }),
    view('8b', 'TAP AGAIN', 'First tap only. Event toast.', function () { return V({ chip: ['TEMPO', 'fill'], big: 'TAP AGAIN', map: tempoMap(1), lines: ['TAP IN TIME', kl('BPM', '120'), kl('SWING', '0%'), EXIT_L] }); }),
    T('8c', 'TEMPO, playing', 'The bottom row is a quarter-note counter. Solid is the current beat.', 2000, function (fb, t) {
      var step = Math.floor(t / 125) % 16;
      show(fb, V({ chip: ['TEMPO', 'fill'], big: '120 BPM', transport: step % 4 === 0 ? 'playinv' : 'play', head: step, map: tempoMap(Math.floor(step / 4) + 1), lines: ['TAP IN TIME', kl('BPM', '120'), kl('SWING', '0%'), EXIT_L] }));
    }),
    view('9a', 'STEP, latched', 'Pads are the 16 steps of the picked sound. Pad 1 is step 1, bottom left.', function () { return V({ chip: ['STEP', 'fill'], map: stepMap(PAT[0], -1), lines: ['PAD = STEP', K_TONE, K_DECAY, EXIT_L] }); }),
    view('9b', 'STEP, held', 'Same pads, outline chip.', function () { return V({ chip: ['STEP', 'outline'], map: stepMap(PAT[0], -1), lines: ['PAD = STEP', K_TONE, K_DECAY, EXIT_H] }); }),
    T('9c', 'STEP, playing', 'The playhead walks the map: a hole on a lit step, a mark on an unlit one.', 2000, function (fb, t) {
      var step = Math.floor(t / 125) % 16;
      show(fb, V({ chip: ['STEP', 'fill'], transport: step % 4 === 0 ? 'playinv' : 'play', head: step, map: stepMap(PAT[0], step), lines: ['PAD = STEP', K_TONE, K_DECAY, EXIT_L] }));
    }),
    view('10a', 'MUTE, latched', 'Kick and tom high are muted. The strip dims because the picked sound is muted.', function () { return V({ chip: ['MUTE', 'fill'], dim: true, map: mapStr(0, null, [0, 6]), lines: ['PAD = MUTE', K_TONE, K_DECAY, EXIT_L] }); }),
    view('10b', 'MUTE, held', 'Outline chip.', function () { return V({ chip: ['MUTE', 'outline'], dim: true, map: mapStr(0, null, [0, 6]), lines: ['PAD = MUTE', K_TONE, K_DECAY, EXIT_H] }); })
  ]);

  /* 11-12 shift */
  var sheetFrames = function (t) {
    var a = 400, b = 2000;
    function band(k) { return t >= a + 100 * k && t < b + 100 * k; }
    return [band(0), band(1), band(2)];
  };
  grp('SHIFT', 'SHIFT shows a badge in the header and relabels the knobs. Hold it a little longer and the help sheet wipes in.', [
    view('11a', 'SHIFT held', 'Inverted S badge. Chip stays HOME. Knobs are pitch, level and box volume.', function () { return V({ shift: true, lines: SHIFT_LINES }); }),
    view('11b', 'SHIFT inside STEP', 'Mode, SHIFT and the pads all show at once. The badge never takes over the chip.', function () { return V({ chip: ['STEP', 'fill'], shift: true, map: stepMap(PAT[0], -1), lines: SHIFT_LINES }); }),
    T('12a', 'SHIFT help sheet', 'After 400 ms with nothing used. Three bands wipe in top-down, and out the same way on release. Header and strip stay.', 3000, function (fb, t) {
      show(fb, V({ shift: true, lines: SHIFT_LINES, bands: t >= 400 ? sheetFrames(t) : null }));
    })
  ]);

  /* 13 live */
  grp('LIVE', 'Hold LIVE and pads play and record on the nearest step.', [
    view('13a', 'LIVE, stopped', 'Outline chip. The beat has to be playing to record.', function () { return V({ chip: ['LIVE', 'outline'], lines: ['PLAY TO REC', K_TONE, K_DECAY, kl('ECHO', '0%')] }); }),
    view('13b', 'LIVE, recording', 'REC chip, rec dot. The step you just hit flashes full height.', function () { return V({ chip: ['REC', 'fill'], transport: 'rec', head: 8, flash: 8, map: mapStr(1, [1], null), big: 'SNARE', steps: sn.concat([8]), lines: ['HITS RECORD', K_TONE, K_DECAY, kl('ECHO', '0%')] }); }),
    view('13c', '+6 HITS', 'After letting go of LIVE. Event toast.', function () { return V({ transport: 'play', head: 3, big: '+6 HITS', map: mapStr(0, [0], null) }); })
  ]);

  /* 14 knobs */
  grp('Knobs', 'After a sound or layer change a knob waits until it reaches that setting. The arrow on its line says which way to turn.', [
    view('14a', 'Knob caught', 'TONE has reached the setting and now applies. No arrow.', function () { return V({ lines: ['PADS PLAY', kl('TONE', '1800HZ'), K_DECAY, kl('ECHO', '0%')] }); }),
    view('14b', 'Knob not caught', 'DECAY is parked below the setting. The arrow points the way up.', function () { return V({ lines: ['PADS PLAY', K_TONE, kl('DECAY', '350MS', '>'), kl('ECHO', '0%')] }); }),
    view('14c', 'TONE OFF', 'Knob all the way up turns the tone filter off.', function () { return V({ lines: ['PADS PLAY', kl('TONE', 'OFF'), K_DECAY, kl('ECHO', '0%')] }); }),
    view('14d', 'PITCH +3', 'SHIFT and TONE bend the picked sound. No catch needed.', function () { return V({ shift: true, lines: ['SHIFT=2ND JOB', kl('PITCH', '+3'), kl('LEVEL', '90%'), kl('VOL', '60%')] }); })
  ]);

  /* 15-16 save and errors */
  grp('Save and errors', 'Save is SHIFT and PLAY held half a second. Errors invert the big line and add a ! to the header if a hook is paused.', [
    T('15a', 'Save: hold, then SAVED', 'The bar fills over 500 ms. SAVED lands with one glitch frame.', 2200, function (fb, t) {
      if (t < 500) show(fb, V({ shift: true, lines: SHIFT_LINES, big: 'SAVE', bigBar: t / 500 }));
      else show(fb, V({ shift: true, lines: SHIFT_LINES, big: 'SAVED', bigDx: t < 550 ? 2 : 0, bigXor: t < 550 ? 15 : -1 }));
    }),
    view('15b', 'SAVED, glitch frame', 'Big line shifts 2 px and an XOR scanline crosses it, for one refresh.', function () { return V({ big: 'SAVED', bigDx: 2, bigXor: 15 }); }),
    view('15c', 'NO SAVE', 'Error, inverted, 2.5 s.', function () { return V({ big: 'NO SAVE', bigInv: true }); }),
    view('16a', 'ERR L12', 'Team code error with the line number. The ! shows while a hook is paused.', function () { return V({ big: 'ERR L12', bigInv: true, hook: true }); })
  ]);

  /* 17 demo */
  grp('Demo lock', 'Only pads and PLAY work. Team code keeps running.', [
    view('17a', 'DEMO, idle', 'Fill chip. Knob lines blank out.', function () { return V({ chip: ['DEMO', 'fill'], lines: ['PADS + PLAY', '', 'KNOBS LOCKED', ''] }); }),
    view('17b', 'LOCKED', 'A blocked key or knob. Confirm toast, 1.5 s.', function () { return V({ chip: ['DEMO', 'fill'], big: 'LOCKED', lines: ['PADS + PLAY', '', 'KNOBS LOCKED', ''] }); })
  ]);

  /* 18-19 toasts */
  grp('Messages', 'Toasts live only in the big line. Mode changes never toast. Text is cut to 10 characters.', [
    view('18a', 'Gesture: tempo', 'A swipe changed the BPM. The header follows.', function () { return V({ bpm: 125, big: '125 BPM' }); }),
    view('18b', 'Gesture: pattern', 'Swipe to the next pattern.', function () { return V({ pat: 2, big: 'PAT 2' }); }),
    view('18c', 'Gesture: new beat', 'Shake. Undoable.', function () { return V({ pat: 4, big: 'NEW BEAT' }); }),
    view('18d', 'Gesture: cleared', 'Hard shake. Undoable.', function () { return V({ big: 'CLEARED' }); }),
    view('19a', 'UNDO', 'SHIFT and LIVE.', function () { return V({ shift: true, lines: SHIFT_LINES, big: 'UNDO' }); }),
    view('19b', 'REDO', 'Press it again.', function () { return V({ shift: true, lines: SHIFT_LINES, big: 'REDO' }); }),
    view('19c', 'NO UNDO', 'Nothing to undo yet. Event toast.', function () { return V({ shift: true, lines: SHIFT_LINES, big: 'NO UNDO' }); }),
    view('19d', 'RESET KICK', 'SHIFT and SOUND.', function () { return V({ shift: true, lines: SHIFT_LINES, big: 'RESET KICK' }); }),
    view('19e', 'RESET 120', 'SHIFT and TEMPO.', function () { return V({ shift: true, lines: SHIFT_LINES, big: 'RESET 120' }); })
  ]);

  /* 20 mic */
  var MIC_LINES = ['', '', '', ''];
  grp('Mic', 'Recording a sound from the mic. The line copy for this state is not in the spec yet, so the lines are blank.', [
    view('20a', 'MIC, recording', 'Fill chip. Confirm toast.', function () { return V({ chip: ['MIC', 'fill'], big: 'RECORD 2S', lines: MIC_LINES }); }),
    view('20b', 'GOT CLIP', 'Back to HOME with a confirm toast.', function () { return V({ big: 'GOT CLIP' }); }),
    view('20c', 'NO SOUND', 'Nothing came in. Error, inverted.', function () { return V({ big: 'NO SOUND', bigInv: true }); })
  ]);

  /* 21-22 team text */
  grp('Team text', 'Anything a student prints with box.screen.text goes in the big line. Lines A to D stay the box\'s.', [
    view('21a', 'Team text: DROP!', 'A confirm-level toast for the seconds the team asks for. Queued one deep.', function () { return V({ transport: 'play', head: 6, big: 'DROP!', map: mapStr(0, null, null) }); }),
    view('21b', 'on_start text', 'Shown right after the hand-off, so the boot no longer overwrites it.', function () { return V({ big: 'MY BEAT!' }); }),
    view('22a', 'play_view = bpm', 'Resting text shows the tempo instead of the sound name.', function () { return V({ big: '120 BPM' }); })
  ]);

  /* 23 reference */
  grp('Reference: type and tiles', 'The pixel type and tile art the screens are made of. Review these first.', [
    T('23a', 'F57 type, scale 1', 'A to Z, 0 to 9, punctuation and icons in 6x8 tiles.', 0, function (fb) {
      var r = R();
      r.t57(fb, 'ABCDEFGHIJKLMNOPQRSTU', 1, 1, false);
      r.t57(fb, 'VWXYZ0123456789', 1, 9, false);
      r.t57(fb, ' +-%>:<./!?#=', 1, 17, false);
      r.t57(fb, r.PLAY + r.STOP + r.REC, 1, 25, false);
      r.t57(fb, 'S', 25, 25, true);
      r.t57(fb, 'SOUND PATTERN TEMPO', 1, 33, false);
      r.t57(fb, 'STEP MUTE LIVE SHIFT', 1, 41, false);
      r.t57(fb, 'PLAY SAVE UNDO COPY', 1, 49, false);
    }),
    T('23b', 'F57B type, scale 2 and 3', 'The big line is 10 columns at scale 2. The short team card uses scale 3.', 0, function (fb) {
      var r = R();
      r.t57b(fb, 'KICK SNARE', 4, 1, 2, 1);
      r.t57b(fb, 'HAT CLOSED', 4, 16, 2, 1);
      r.t57b(fb, 'BEATLAB', 1, 36, 3, 1);
    }),
    T('23c', 'Map tiles', 'Art is 7x7 inside an 8x8 cell. Eight tiles cover every mode.', 0, function (fb) {
      var r = R(), codes = 'BDOSMHXP', names = ['BLANK', 'DOT', 'OUTLINE', 'SOLID', 'MARK', 'HOLE', 'MUTED', 'PLUS'];
      for (var i = 0; i < 8; i++) {
        var x = 2 + (i % 4) * 32, y = 12 + Math.floor(i / 4) * 20;
        r.mapTileAt(fb, x, y, codes.charAt(i));
        r.rectO(fb, x - 1, y - 1, 9, 9);
        r.t57(fb, names[i].slice(0, 3), x + 10, y - 1, false);
      }
    }),
    T('23d', 'Strip tiles', 'Rows 0 to 1 are only ever the playhead. Dim is a 50% pattern for a muted sound.', 0, function (fb) {
      var r = R(), kinds = [{}, { beat: 1 }, { on: 1 }, { on: 1, dim: 1 }, { on: 1, head: 1 }, { flash: 1 }], names = ['OFF', 'OFFBT', 'ON', 'DIM', 'HEAD', 'FLASH'];
      for (var i = 0; i < 6; i++) {
        var x = (i % 3) * 42, y = 12 + Math.floor(i / 3) * 24;
        r.stripTileAt(fb, x, y, kinds[i]);
        r.t57(fb, names[i], x + 10, y, false);
      }
    })
  ]);

  BOX.groups = groups;
}());
