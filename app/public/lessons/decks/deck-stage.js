// <deck-stage width="1920" height="1080"> with one <section data-label="..."> per slide.
// Scales the slides to fit any screen (letterboxed), moves with arrow keys, space, Page Up/Down, or a tap on the
// left or right third, keeps the slide number in the URL (#3), prints one page per slide, and shows the teacher's
// notes (an <aside class="notes"> in a slide) when N is pressed. F goes full screen. No libraries.
(function () {
  if (customElements.get('deck-stage')) return;

  class DeckStage extends HTMLElement {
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
      this.style.setProperty('--deck-w', this.w + 'px');
      this.style.setProperty('--deck-h', this.h + 'px');
      this.slides.forEach((s, i) => {
        s.classList.add('deck-slide');
        s.setAttribute('data-screen-label', s.dataset.label || 'Slide ' + (i + 1));
        s.setAttribute('aria-roledescription', 'slide');
        s.setAttribute('aria-label', (i + 1) + ' of ' + this.slides.length + ': ' + (s.dataset.label || ''));
      });
      this.buildChrome();
      this.index = this.fromHash();
      this.show(this.index, false);
      this.fit();
      window.addEventListener('resize', () => this.fit());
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
        '<button type="button" class="deck-notes-btn" aria-pressed="false">Notes</button>';
      document.body.appendChild(bar);
      bar.querySelector('.deck-prev').addEventListener('click', () => this.go(-1));
      bar.querySelector('.deck-next').addEventListener('click', () => this.go(1));
      bar.querySelector('.deck-notes-btn').addEventListener('click', () => this.toggleNotes());
      this.count = bar.querySelector('.deck-count');
      this.notesBtn = bar.querySelector('.deck-notes-btn');
      const notes = document.createElement('div');
      notes.className = 'deck-notes';
      notes.hidden = true;
      document.body.appendChild(notes);
      this.notes = notes;
    }

    fromHash() {
      const n = parseInt(location.hash.slice(1), 10);
      return Number.isFinite(n) ? Math.min(Math.max(n - 1, 0), this.slides.length - 1) : 0;
    }

    fit() {
      const s = Math.min(window.innerWidth / this.w, (window.innerHeight - 56) / this.h);
      this.style.setProperty('--deck-scale', String(Math.max(s, 0.1)));
    }

    show(i, push) {
      this.index = i;
      this.slides.forEach((s, j) => {
        s.hidden = j !== i;
        s.classList.toggle('is-current', j === i);
      });
      this.count.textContent = (i + 1) + ' / ' + this.slides.length;
      const aside = this.slides[i].querySelector('aside.notes');
      this.notes.textContent = aside ? aside.textContent.trim() : '';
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
      if (e.target instanceof Element && (e.target.closest('input, textarea, select, [contenteditable]') ||
          (e.key === ' ' && e.target.closest('button, a, summary')))) return;
      if (['ArrowRight', 'PageDown', ' '].includes(e.key)) { e.preventDefault(); this.go(1); }
      else if (['ArrowLeft', 'PageUp'].includes(e.key)) { e.preventDefault(); this.go(-1); }
      else if (e.key === 'Home') this.show(0);
      else if (e.key === 'End') this.show(this.slides.length - 1);
      else if (e.key === 'n' || e.key === 'N') this.toggleNotes();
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
