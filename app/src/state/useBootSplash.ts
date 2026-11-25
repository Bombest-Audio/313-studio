// The boot animation on the picture of the box: the same splash.bin the box plays, shown one frame at a time.
import { useEffect, useRef } from 'preact/hooks';
import splashUrl from '../../../firmware/CIRCUITPY/splash.bin?url';
import { CARD_TOTAL_MS, cardFrame, parseSplash, splashFrameAt, SPLASH_TOTAL_MS, type Splash } from '../ui/splash';

/**
 * Returns play(bootText, logo): start the animation, the way the box plays it when it starts, with the team's card
 * after it if there is one. show(frame) is called with each
 * frame, then with null when it is over. With no animation file, play() does nothing.
 */
export function useBootSplash(show: (frame: Uint8Array | null) => void): (bootText: string, logo?: readonly number[] | null) => void {
  const file = useRef<Splash | null>(null);
  const timer = useRef<number | undefined>(undefined);

  useEffect(() => {
    fetch(splashUrl)
      .then((r) => r.arrayBuffer())
      .then((b) => { file.current = parseSplash(new Uint8Array(b)); })
      .catch(() => { /* no animation file: the picture of the box just skips the boot */ });
    return () => window.clearInterval(timer.current);
  }, []);

  return function play(bootText, logo) {
    const splash = file.current;
    window.clearInterval(timer.current);
    if (!splash) return;
    const card = cardFrame(splash, bootText, logo);
    const started = performance.now();
    show(splash.frames[0]);
    timer.current = window.setInterval(() => {
      const t = performance.now() - started;
      if (t >= (card ? CARD_TOTAL_MS : SPLASH_TOTAL_MS)) {
        window.clearInterval(timer.current);
        show(null);
      } else {
        show(card && t >= SPLASH_TOTAL_MS ? card : splash.frames[splashFrameAt(splash, t)]);
      }
    }, splash.msPerFrame);
  };
}
