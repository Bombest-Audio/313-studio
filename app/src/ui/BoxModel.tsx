import { useRef } from 'preact/hooks';
import type { Project } from '../project/types';
import type { Hand } from '../serial/link';
import baseUrl from '../assets/box/base.webp';
import keyUrl from '../assets/box/key.webp';
import knobUrl from '../assets/box/knob.webp';
import padUrl from '../assets/box/pad.webp';
import shoulderUrl from '../assets/box/shoulder.webp';
import {
  dragKnob, FACE_KEYS, FACE_KEY_SIZE, KNOBS, KNOB_SIZE, OLED_SCREEN, PAD_SIZE, PADS, PICTURE, SHOULDER_KEYS,
  SHOULDER_SIZE, stepKnob,
} from './boxLayout';
import type { Live } from './live';
import { Oled } from './Oled';
import { idleScreen } from './oledView';

const KNOB_SWEEP_DEGREES = 270;

/**
 * Props that make an element press like a finger: down on press, up on release, and up again if the press is lost.
 * `held` remembers what is down between renders, so a release always matches its press.
 */
function pressable(held: Set<string>, id: string, send: (on: boolean) => void) {
  const set = (on: boolean) => {
    if (on === held.has(id)) return;
    if (on) held.add(id);
    else held.delete(id);
    send(on);
  };
  return {
    onPointerDown: (e: PointerEvent) => {
      (e.currentTarget as Element).setPointerCapture?.(e.pointerId);
      set(true);
    },
    onPointerUp: () => set(false),
    onPointerCancel: () => set(false),
    onLostPointerCapture: () => set(false),
    onKeyDown: (e: KeyboardEvent) => {
      if (e.key !== 'Enter' && e.key !== ' ') return;
      e.preventDefault();
      if (!e.repeat) set(true);
    },
    onKeyUp: (e: KeyboardEvent) => {
      if (e.key === 'Enter' || e.key === ' ') set(false);
    },
    onBlur: () => set(false),
  };
}

/**
 * The 313 Box as a picture of the real parts on a 3D-printed face plate. Pads and keys light up when pressed on the box.
 * With `onHand` (the pretend box) pads, keys and knobs can be pressed and turned here; without it a pad click plays its sound.
 */
export function BoxModel(props: { project: Project; live: Live; onPad: (n: number) => void; onHand?: (hand: Hand) => void }) {
  const { project, live, onHand } = props;
  const keyDown = (name: string) => live.keys.includes(name);
  const held = useRef(new Set<string>());
  const drag = useRef<{ knob: number; startY: number; startValue: number } | null>(null);

  function keyHandlers(name: string) {
    return onHand ? pressable(held.current, 'key ' + name, (on) => onHand({ key: name, on })) : {};
  }

  function padHandlers(n: number) {
    if (onHand) return pressable(held.current, 'pad ' + n, (on) => onHand({ pad: n, on }));
    return {
      onClick: () => props.onPad(n),
      onKeyDown: (e: KeyboardEvent) => {
        if (e.key === 'Enter' || e.key === ' ') { e.preventDefault(); props.onPad(n); }
      },
    };
  }

  function knobHandlers(i: number) {
    if (!onHand) return {};
    return {
      onPointerDown: (e: PointerEvent) => {
        (e.currentTarget as Element).setPointerCapture?.(e.pointerId);
        drag.current = { knob: i, startY: e.clientY, startValue: live.knobs[i] };
      },
      onPointerMove: (e: PointerEvent) => {
        const d = drag.current;
        if (d && d.knob === i) onHand({ knob: i, v: dragKnob(d.startValue, e.clientY - d.startY) });
      },
      onPointerUp: () => { drag.current = null; },
      onPointerCancel: () => { drag.current = null; },
      onKeyDown: (e: KeyboardEvent) => {
        if (e.key !== 'ArrowUp' && e.key !== 'ArrowDown') return;
        e.preventDefault();
        onHand({ knob: i, v: stepKnob(live.knobs[i], e.key === 'ArrowUp' ? 1 : -1) });
      },
    };
  }

  /** A picture of one part, centred on its spot. `down` presses it in. */
  const cap = (url: string, spot: { x: number; y: number }, size: { width: number; height: number }, down: boolean) => (
    <image
      href={url}
      x={spot.x - size.width / 2}
      y={spot.y - size.height / 2}
      width={size.width}
      height={size.height}
      class={'bm-cap' + (down ? ' down' : '')}
    />
  );

  return (
    <svg
      class={'boxmodel' + (onHand ? ' hands' : '')}
      viewBox={`${PICTURE.x} ${PICTURE.y} ${PICTURE.width} ${PICTURE.height}`}
      role="group"
      aria-label="The 313 Box"
    >
      <defs>
        <filter id="bm-cast" x="-30%" y="-30%" width="170%" height="170%">
          <feDropShadow dx="0.35" dy="0.45" stdDeviation="0.35" flood-color="#000" flood-opacity="0.5" />
        </filter>
        <filter id="bm-blur" x="-30%" y="-30%" width="160%" height="160%">
          <feGaussianBlur stdDeviation="0.5" />
        </filter>
      </defs>
      <image href={baseUrl} x={PICTURE.x} y={PICTURE.y} width={PICTURE.width} height={PICTURE.height} />
      <Oled screen={live.screen ?? idleScreen(project)} splash={live.splash} {...OLED_SCREEN} />

      {SHOULDER_KEYS.map((k) => (
        <g key={k.name} class={onHand ? 'bm-touch' : ''} role={onHand ? 'button' : undefined} tabindex={onHand ? 0 : undefined}
          aria-label={onHand ? `${k.name} key` : undefined} {...keyHandlers(k.name)}>
          <rect x={k.x - 5} y={k.y - 3} width="10" height="6" class="bm-hit" />
          {cap(shoulderUrl, k, SHOULDER_SIZE, keyDown(k.name))}
          {keyDown(k.name) && <rect x={k.x - 4.3} y={k.y - 2.1} width="8.6" height="4.2" rx="0.9" class="bm-glow" />}
        </g>
      ))}

      {KNOBS.map((k, i) => {
        const value = live.knobs[i];
        const turn = -KNOB_SWEEP_DEGREES / 2 + value * KNOB_SWEEP_DEGREES;
        const percent = Math.round(value * 100);
        const turnable = onHand
          ? { role: 'slider' as const, tabindex: 0, 'aria-valuemin': 0, 'aria-valuemax': 100, 'aria-valuenow': percent, 'aria-label': `${k.name} knob`, class: 'bm-touch bm-turn' }
          : { role: 'img' as const, 'aria-label': `${k.name} knob ${percent}%` };
        return (
          <g key={k.name} {...turnable} {...knobHandlers(i)}>
            <circle cx={k.x + 0.5} cy={k.y + 0.7} r="7.4" class="bm-knob-shadow" filter="url(#bm-blur)" />
            <circle cx={k.x} cy={k.y} r="8" class="bm-hit" />
            <g transform={`rotate(${turn} ${k.x} ${k.y})`}>
              <image href={knobUrl} x={k.x - KNOB_SIZE.width / 2} y={k.y - KNOB_SIZE.height / 2} width={KNOB_SIZE.width} height={KNOB_SIZE.height} class="bm-knob-pic" />
            </g>
          </g>
        );
      })}

      {FACE_KEYS.map((k) => (
        <g key={k.name} class={onHand ? 'bm-touch' : ''} role={onHand ? 'button' : undefined} tabindex={onHand ? 0 : undefined}
          aria-label={onHand ? `${k.name} key` : undefined} {...keyHandlers(k.name)}>
          <circle cx={k.x} cy={k.y} r="4.6" class="bm-hit" />
          {cap(keyUrl, k, FACE_KEY_SIZE, keyDown(k.name))}
          {keyDown(k.name) && <circle cx={k.x} cy={k.y} r="3.5" class="bm-glow" />}
        </g>
      ))}

      {PADS.map((spot, n) => {
        const sound = project.pads[n];
        const label = `Pad ${n + 1}: ${sound ?? 'empty'}`;
        const lit = live.lit.includes(n);
        return (
          <g key={n} class="bm-touch" role="button" tabindex={0} aria-label={label} {...padHandlers(n)}>
            <title>{label}</title>
            <rect x={spot.x - 4.6} y={spot.y - 3.8} width="9.2" height="7.6" class="bm-hit" />
            {cap(padUrl, spot, PAD_SIZE, lit)}
            {lit && <rect x={spot.x - 4.3} y={spot.y - 3.5} width="8.6" height="7" rx="1" class="bm-glow" />}
          </g>
        );
      })}
    </svg>
  );
}
