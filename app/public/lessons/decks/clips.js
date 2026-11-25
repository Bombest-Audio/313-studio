// The three sound clips on the kickoff deck. A click plays one and stops the others. A second click stops it.
(() => {
  let playing = null;
  const stop = () => {
    if (!playing) return;
    playing.audio.pause();
    playing.button.setAttribute('aria-pressed', 'false');
    playing = null;
  };
  for (const button of document.querySelectorAll('button.clip')) {
    const audio = new Audio(`../audio/${button.dataset.clip}.mp3`);
    audio.preload = 'auto';
    button.setAttribute('aria-pressed', 'false');
    audio.addEventListener('ended', stop);
    button.addEventListener('click', () => {
      const same = playing?.button === button;
      stop();
      if (same) return;
      audio.currentTime = 0;
      playing = { audio, button };
      button.setAttribute('aria-pressed', 'true');
      audio.play().catch(() => { if (playing?.audio === audio) stop(); });      // another clip may be on by now
    });
  }
})();
