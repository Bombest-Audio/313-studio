// Shared helpers for the 313 Box lessons: the list of lessons, a canvas stage that redraws every frame, and a way
// to play a sound the page worked out. No libraries. Each lesson page adds its own model and drawing.
var Lab = (function () {
  var HOME = ['index.html', '313 Box Lab'];
  var TEAM = [
    ['team-kickoff.html', 'Pick your roles'],
    ['team-idea.html', 'Turn an idea into a test'],
    ['team-sound.html', 'Connect and make a sound'],
    ['team-beat.html', 'Make a beat and a move'],
    ['team-code.html', 'Try one change in code'],
    ['team-demo.html', 'Build, rehearse, and pitch']
  ];
  var TEAM_DEMOS = [
    ['beat-grid.html', 'A beat is a grid'],
    ['mapping.html', 'Make it move'],
    ['hooks.html', 'Run my code'],
    ['make-it-yours.html', 'Make it yours with AI']
  ];
  var BUILD = [
    ['rhythm-game.html', 'Make a rhythm game'],
    ['music-theory.html', 'Teach chords and progressions']
  ];
  var ADVANCED = [
    ['advanced.html', 'Optional advanced audio'],
    ['path.html', 'Python to speaker'],
    ['pops.html', 'Why it popped'],
    ['memory.html', 'Taking out the trash'],
    ['shorter-cleanup.html', 'A shorter cleanup'],
    ['timing.html', 'On the beat'],
    ['four-ways.html', 'Four ways to make sound'],
    ['detective.html', 'How we found it']
  ];
  var C = {};
  var KEYS = ['bg', 'panel', 'line', 'fg', 'muted', 'amber', 'teal', 'red', 'blue', 'dim', 'on-amber'];
  var F = {
    label: '600 12px "Public Sans", system-ui, sans-serif',
    small: '11px "JetBrains Mono", ui-monospace, monospace',
    head: '600 13px "Oswald", "Arial Narrow", sans-serif',
    tiny: '600 11px "JetBrains Mono", ui-monospace, monospace'
  };

  function colors() {
    var cs = getComputedStyle(document.documentElement);
    KEYS.forEach(function (k) { C[k] = cs.getPropertyValue('--' + k).trim(); });
    return C;
  }

  function here() { return (location.pathname.split('/').pop() || 'index.html'); }

  // The row of links at the top and the previous / next links at the bottom.
  function nav() {
    var page = here(), top = document.getElementById('topnav'), pager = document.getElementById('pager');
    var track = [TEAM, TEAM_DEMOS, BUILD, ADVANCED].find(function (group) {
      return group.some(function (lesson) { return lesson[0] === page; });
    }) || TEAM;
    var at = track.findIndex(function (lesson) { return lesson[0] === page; });
    if (top) {
      var links = [HOME, ['index.html#everyone', 'Everyone'], ADVANCED[0]];
      if (at >= 0 && track[at] !== ADVANCED[0]) links.push(track[at]);
      top.innerHTML = links.map(function (lesson, i) {
        return '<a href="' + lesson[0] + '"' + (i === 0 ? ' class="home"' : '') +
          (lesson[0] === page ? ' aria-current="page"' : '') + '>' + lesson[1] + '</a>';
      }).join('');
    }
    if (pager && at >= 0) {
      var prev = track[at - 1], next = track[at + 1];
      pager.innerHTML = (prev ? '<a href="' + prev[0] + '">Back: ' + prev[1] + '</a>' :
        '<a href="index.html">Back to the lesson plan</a>') +
        (next ? '<a href="' + next[0] + '">Next: ' + next[1] + '</a>' : '');
    }
  }

  // A canvas that fills its box and redraws every frame. draw(ctx, W, H, C, dt) gets the size in CSS pixels and the
  // seconds since the last frame (0 while paused). height(W) says how tall the canvas should be for a width.
  function stage(canvas, opts) {
    var ctx = canvas.getContext('2d'), W = 300, H = 200, last = 0, frame = 0;
    var still = window.matchMedia && matchMedia('(prefers-reduced-motion: reduce)').matches;
    var api = { running: !still, W: W, H: H, still: still };
    function resize() {
      W = Math.max(280, canvas.parentElement.clientWidth - 20);
      H = opts.height ? opts.height(W) : 300;
      var dpr = Math.min(2, window.devicePixelRatio || 1);
      canvas.style.height = H + 'px'; canvas.width = Math.round(W * dpr); canvas.height = Math.round(H * dpr);
      ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
      api.W = W; api.H = H;
    }
    function loop(now) {
      var dt = Math.min(0.05, (now - last) / 1000 || 0); last = now;
      if (frame++ % 40 === 0) colors();
      ctx.clearRect(0, 0, W, H);
      opts.draw(ctx, W, H, C, api.running ? dt : 0);
      requestAnimationFrame(loop);
    }
    colors(); resize();
    if (still) {
      // People who asked for less motion get a finished picture first, and a button to play it if they want.
      for (var i = 0; i < (opts.prewarm || 0); i++) opts.draw(ctx, W, H, C, 0.016);
      if (!opts.ownButton) {
        var b = document.createElement('button'); b.type = 'button'; b.style.margin = '8px 4px 0';
        canvas.insertAdjacentElement('afterend', b); playButton(b, api, 'Play the animation');
      }
    }
    if (window.ResizeObserver) new ResizeObserver(resize).observe(canvas.parentElement); else window.addEventListener('resize', resize);
    requestAnimationFrame(loop);
    return api;
  }

  // Wire a Play / Pause button to a stage.
  function playButton(button, st, playText) {
    function label() { button.textContent = st.running ? 'Pause' : (playText || 'Play'); }
    button.addEventListener('click', function () { st.running = !st.running; label(); });
    label();
  }

  function rr(ctx, x, y, w, h, r) {
    ctx.beginPath(); ctx.moveTo(x + r, y); ctx.arcTo(x + w, y, x + w, y + h, r); ctx.arcTo(x + w, y + h, x, y + h, r);
    ctx.arcTo(x, y + h, x, y, r); ctx.arcTo(x, y, x + w, y, r); ctx.closePath();
  }
  function text(ctx, s, x, y, color, font, align) {
    ctx.fillStyle = color; ctx.font = font || F.label; ctx.textAlign = align || 'left'; ctx.textBaseline = 'middle'; ctx.fillText(s, x, y);
  }
  function box(ctx, x, y, w, h, title, sub, active, color) {
    rr(ctx, x + 0.5, y + 0.5, w - 1, h - 1, 6); ctx.fillStyle = C.bg; ctx.fill();
    ctx.lineWidth = active ? 2 : 1; ctx.strokeStyle = active ? (color || C.amber) : C.line; ctx.stroke();
    if (title) text(ctx, title, x + 10, y + 16, active ? C.fg : C.muted, F.head);
    if (sub) text(ctx, sub, x + 10, y + 34, C.muted, F.small);
  }

  // Play samples the page worked out. make(sampleRate) returns a Float32Array. Needs a click: browsers only allow
  // sound after the person does something. The button shows what is happening and comes back when the sound ends.
  var actx = null;
  function play(button, make, playingText) {
    var idle = button.dataset.idle || (button.dataset.idle = button.textContent);
    try {
      actx = actx || new (window.AudioContext || window.webkitAudioContext)();
      var data = make(actx.sampleRate);
      var buf = actx.createBuffer(1, data.length, actx.sampleRate);
      buf.getChannelData(0).set(data);
      var node = actx.createBufferSource(); node.buffer = buf; node.connect(actx.destination);
      if (actx.state === 'suspended') actx.resume();
      node.start();
      button.textContent = playingText || 'Playing'; button.disabled = true;
      node.onended = function () { button.textContent = idle; button.disabled = false; };
    } catch (e) { button.textContent = 'Sound is not available here'; }
  }
  // Fade the first and last few ms so the sound itself does not click.
  function fade(data, sr) {
    var n = Math.floor(sr * 0.008);
    for (var i = 0; i < n && i < data.length; i++) { var g = i / n; data[i] *= g; data[data.length - 1 - i] *= g; }
    return data;
  }
  // A short click-like drum tick starting at sample `at`, added into data.
  // Copy text when a button is pressed, and say so on the button for a moment.
  function copy(button, text) {
    var idle = button.dataset.idle || (button.dataset.idle = button.textContent);
    function say(t) { button.textContent = t; setTimeout(function () { button.textContent = idle; }, 1500); }
    try { navigator.clipboard.writeText(text).then(function () { say('Copied'); }, function () { say('Select the text and press Ctrl+C'); }); }
    catch (e) { say('Select the text and press Ctrl+C'); }
  }
  function tick(data, sr, at, freq, vol) {
    var len = Math.floor(sr * 0.045);
    for (var i = 0; i < len && at + i < data.length; i++) {
      if (at + i < 0) continue;
      var env = Math.exp(-i / (sr * 0.008));
      data[at + i] += (vol || 0.6) * env * Math.sin(2 * Math.PI * (freq || 1800) * i / sr);
    }
  }

  document.addEventListener('DOMContentLoaded', nav);
  return { LESSONS: [HOME].concat(TEAM, TEAM_DEMOS, BUILD, ADVANCED), C: C, F: F, colors: colors, stage: stage, playButton: playButton, rr: rr, text: text, box: box,
           play: play, fade: fade, tick: tick, copy: copy, el: function (id) { return document.getElementById(id); } };
})();
