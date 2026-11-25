// <deck-stage width="1920" height="1080"> with one <section data-label="..."> per slide.
// Scales the slides to fit any screen (letterboxed), moves with arrow keys, space, Page Up/Down, or a tap on the
// left or right third, keeps the slide number in the URL (#3), prints one page per slide, and shows the teacher's
// notes (an <aside class="notes"> in a slide) when N is pressed. F goes full screen. No libraries.
//
// A timed deck says how long it has: <deck-stage data-slot="25">. Each slide of its core path says how many minutes it
// takes (data-min="4"), and the core path ends at the divider slide (data-extra). T starts the timer: the bar shows the
// time left in the slot and whether the talk is ahead or behind. A reload keeps the timer. Decks with no data-slot have
// no timer. app/test/lessons.test.ts checks that the core minutes add up to the slot.
(function () {
  if (customElements.get('deck-stage')) return;

  var NOTE_PART = /^(TIME|SAY|DO|EXPECT|IF NOT|CUT):/;
  var KEEP_MS = 3 * 60 * 60 * 1000;              // an older saved start is from another rehearsal
  var GRACE_S = 15;                              // this close to the plan counts as on time

  function clock(seconds) {
    var s = Math.max(0, Math.floor(seconds));
    return Math.floor(s / 60) + ':' + String(s % 60).padStart(2, '0');
  }

  /** Where the talk is. mins: the minutes of each core slide. at: the slide showing. elapsed: seconds on the timer.
   *  Returns the seconds left in the slot (below 0 is over) and the seconds behind (below 0 is ahead, 0 is on time).
   *  On an extra slide (at is past the core path) there is no plan, so behind is null. */
  function pace(mins, slot, at, elapsed) {
    var left = slot * 60 - elapsed, start = 0, end;
    if (at >= mins.length) return { left: left, behind: null };
    for (var i = 0; i < at; i++) start += mins[i] * 60;
    end = start + mins[at] * 60;
    var behind = elapsed > end ? elapsed - end : elapsed < start ? elapsed - start : 0;
    return { left: left, behind: Math.abs(behind) <= GRACE_S ? 0 : behind };
  }

  class DeckStage extends HTMLElement {
    static pace = pace;
    static clock = clock;

    connectedCallback() {
      // Defined in <head>, the element connects before its slides are parsed: wait for them.
      if (document.readyState === 'loading') {
        document.addEventListener('DOMContentLoaded', () => this.init(), { once: true });
      } else {
        this.init();
      }
    }

    init() {
      if (this.slides) return;
      this.w = Number(this.getAttribute('width')) || 1920;
      this.h = Number(this.getAttribute('height')) || 1080;
      this.slides = Array.from(this.children).filter((el) => el.tagName === 'SECTION');
      if (!this.slides.length) return;
      this.slotMin = Number(this.dataset.slot) || 0;
      const divider = this.slides.findIndex((s) => s.hasAttribute('data-extra'));
      this.core = divider < 0 ? this.slides.length : divider;
      this.mins = this.slides.slice(0, this.core).map((s) => Number(s.dataset.min) || 0);
      this.style.setProperty('--deck-w', this.w + 'px');
      this.style.setProperty('--deck-h', this.h + 'px');
      this.slides.forEach((s, i) => {
        s.classList.add('deck-slide');
        s.setAttribute('data-screen-label', s.dataset.label || 'Slide ' + (i + 1));
        s.setAttribute('aria-roledescription', 'slide');
        s.setAttribute('aria-label', (i + 1) + ' of ' + this.slides.length + ': ' + (s.dataset.label || ''));
      });
      this.buildChrome();
      this.resumeTimer();
      this.index = this.fromHash();
      this.show(this.index, false);
      this.fit();
      window.addEventListener('resize', () => this.fit());
      new ResizeObserver(() => this.fit()).observe(this.bar);
      window.addEventListener('hashchange', () => this.show(this.fromHash(), false));
      document.addEventListener('keydown', (e) => this.key(e));
      this.addEventListener('click', (e) => this.tap(e));
    }

    buildChrome() {
      const bar = document.createElement('nav');
      bar.className = 'deck-nav';
      bar.setAttribute('aria-label', 'Slides');
      bar.innerHTML =
        '<button type="button" class="deck-prev" aria-label="Previous slide">&larr;</button>' +
        '<span class="deck-count" aria-live="polite"></span>' +
        '<button type="button" class="deck-next" aria-label="Next slide">&rarr;</button>' +
        '<button type="button" class="deck-notes-btn" aria-pressed="false">Notes</button>' +
        '<button type="button" class="deck-timer-btn" hidden></button>' +
        '<span class="deck-timer" role="timer" hidden></span>';
      document.body.appendChild(bar);
      this.bar = bar;
      bar.querySelector('.deck-prev').addEventListener('click', () => this.go(-1));
      bar.querySelector('.deck-next').addEventListener('click', () => this.go(1));
      bar.querySelector('.deck-notes-btn').addEventListener('click', () => this.toggleNotes());
      this.count = bar.querySelector('.deck-count');
      this.notesBtn = bar.querySelector('.deck-notes-btn');
      this.timerBtn = bar.querySelector('.deck-timer-btn');
      this.timer = bar.querySelector('.deck-timer');
      this.timerBtn.hidden = this.timer.hidden = !this.slotMin;
      bar.classList.toggle('is-timed', Boolean(this.slotMin));
      this.timerBtn.addEventListener('click', () => (this.startedAt === null ? this.startTimer() : this.resetTimer()));
      const notes = document.createElement('div');
      notes.className = 'deck-notes';
      notes.hidden = true;
      document.body.appendChild(notes);
      this.notes = notes;
    }

    // ---------- the timer ----------

    timerKey() { return 'deck-timer:' + location.pathname; }

    /** performance.now() keeps the time while the page is open. The wall clock is only for finding the start again after
     *  a reload. */
    resumeTimer() {
      this.startedAt = null;
      if (!this.slotMin) return;
      try {
        const saved = sessionStorage.getItem(this.timerKey());
        const ago = Date.now() - Number(saved);
        if (saved && ago >= 0 && ago < KEEP_MS) this.startedAt = performance.now() - ago;
      } catch (e) { /* storage is blocked: the timer still works until a reload */ }
      setInterval(() => this.drawTimer(), 500);
    }

    startTimer() {
      if (!this.slotMin || this.startedAt !== null) return;
      this.startedAt = performance.now();
      try { sessionStorage.setItem(this.timerKey(), String(Date.now())); } catch (e) { /* see resumeTimer */ }
      this.drawTimer();
    }

    resetTimer() {
      this.startedAt = null;
      try { sessionStorage.removeItem(this.timerKey()); } catch (e) { /* see resumeTimer */ }
      this.drawTimer();
    }

    drawTimer() {
      if (!this.slotMin) return;
      const on = this.startedAt !== null;
      this.timerBtn.textContent = on ? 'Reset timer' : 'Start timer (T)';
      this.timerBtn.classList.toggle('is-waiting', !on);
      const now = pace(this.mins, this.slotMin, this.index, on ? (performance.now() - this.startedAt) / 1000 : 0);
      const here = this.mins[this.index];
      const parts = [on ? (now.left < 0 ? clock(-now.left) + ' over' : clock(now.left) + ' left') : this.slotMin + ' min slot'];
      if (here) parts.push('this slide ' + here + ' min');
      if (on && now.behind !== null) {
        parts.push(now.behind === 0 ? 'on time' : clock(Math.abs(now.behind)) + (now.behind > 0 ? ' behind' : ' ahead'));
      }
      this.timer.textContent = parts.join(' · ');
      this.timer.classList.toggle('is-late', on && (now.left < 0 || now.behind > 0));
    }

    /** "3 / 7" on the core path, then "Extra 2 / 8". */
    position(i) {
      if (i < this.core) return (i + 1) + ' / ' + this.core;
      const extras = this.slides.length - this.core - 1;
      return i === this.core ? 'Extra' : 'Extra ' + (i - this.core) + ' / ' + extras;
    }

    /** The notes of a slide, one line per part, with the part names in bold. */
    drawNotes(aside) {
      const lines = aside ? aside.textContent.trim().split('\n').map((l) => l.trim()).filter(Boolean) : [];
      this.notes.replaceChildren(...lines.map((line) => {
        const p = document.createElement('p'), part = line.match(NOTE_PART);
        if (part) {
          const b = document.createElement('b');
          b.textContent = part[0];
          p.append(b, line.slice(part[0].length));
        } else p.textContent = line;
        return p;
      }));
      this.notes.scrollTop = 0;
    }

    fromHash() {
      const n = parseInt(location.hash.slice(1), 10);
      return Number.isFinite(n) ? Math.min(Math.max(n - 1, 0), this.slides.length - 1) : 0;
    }

    fit() {
      const barHeight = this.bar.offsetHeight;
      document.body.style.setProperty('--deck-nav-height', barHeight + 'px');
      const s = Math.min(window.innerWidth / this.w, (window.innerHeight - barHeight) / this.h);
      this.style.setProperty('--deck-scale', String(Math.max(s, 0.1)));
    }

    show(i, push) {
      this.index = i;
      this.slides.forEach((s, j) => {
        s.hidden = j !== i;
        s.classList.toggle('is-current', j === i);
      });
      this.count.textContent = this.position(i);
      this.drawNotes(this.slides[i].querySelector('aside.notes'));
      this.drawTimer();
      if (push !== false && location.hash !== '#' + (i + 1)) history.replaceState(null, '', '#' + (i + 1));
    }

    go(d) {
      const i = Math.min(Math.max(this.index + d, 0), this.slides.length - 1);
      if (i !== this.index) this.show(i);
    }

    toggleNotes() {
      this.notes.hidden = !this.notes.hidden;
      this.notesBtn.setAttribute('aria-pressed', String(!this.notes.hidden));
    }

    key(e) {
      if (e.ctrlKey || e.metaKey || e.altKey) return;
      if (e.target instanceof Element && (e.target.closest('input, textarea, select, [contenteditable]') ||
          (e.key === ' ' && e.target.closest('button, a, summary')))) return;
      if (['ArrowRight', 'PageDown', ' '].includes(e.key)) { e.preventDefault(); this.go(1); }
      else if (['ArrowLeft', 'PageUp'].includes(e.key)) { e.preventDefault(); this.go(-1); }
      else if (e.key === 'Home') this.show(0);
      else if (e.key === 'End') this.show(this.slides.length - 1);
      else if (e.key === 'n' || e.key === 'N') this.toggleNotes();
      else if (e.key === 't' || e.key === 'T') this.startTimer();
      else if (e.key === 'f' || e.key === 'F') {
        if (document.fullscreenElement) document.exitFullscreen();
        else document.documentElement.requestFullscreen().catch(function () {});
      }
    }

    tap(e) {
      if (e.target.closest('a, button, input, label, summary')) return;
      const r = this.getBoundingClientRect();
      const x = (e.clientX - r.left) / r.width;
      if (x > 0.66) this.go(1);
      else if (x < 0.33) this.go(-1);
    }
  }

  customElements.define('deck-stage', DeckStage);
})();
