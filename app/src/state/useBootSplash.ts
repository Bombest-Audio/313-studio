// The boot animation on the picture of the box: the same splash.bin the box plays, shown one frame at a time.
import { useEffect, useRef } from 'preact/hooks';
import splashUrl from '../../../firmware/CIRCUITPY/splash.bin?url';
import { parseSplash, splashFrameAt, SPLASH_TOTAL_MS, type Splash } from '../ui/splash';

/**
 * Returns play(): start the animation, the way the box plays it when it starts. show(frame) is called with each
 * frame, then with null when it is over. With no animation file, play() does nothing.
 */
export function useBootSplash(show: (frame: Uint8Array | null) => void): () => void {
  const file = useRef<Splash | null>(null);
  const timer = useRef<number | undefined>(undefined);

  useEffect(() => {
    fetch(splashUrl)
      .then((r) => r.arrayBuffer())
      .then((b) => { file.current = parseSplash(new Uint8Array(b)); })
      .catch(() => { /* no animation file: the picture of the box just skips the boot */ });
    return () => window.clearInterval(timer.current);
  }, []);

  return function play() {
    const splash = file.current;
    window.clearInterval(timer.current);
    if (!splash) return;
    const started = performance.now();
    show(splash.frames[0]);
    timer.current = window.setInterval(() => {
      const t = performance.now() - started;
      if (t >= SPLASH_TOTAL_MS) {
        window.clearInterval(timer.current);
        show(null);
      } else {
        show(splash.frames[splashFrameAt(splash, t)]);
      }
    }, splash.msPerFrame);
  };
}
