import { useRef } from 'preact/hooks';
import type { Project } from '../project/types';
import type { Hand } from '../serial/link';
import {
  dragKnob, FACE_KEYS, KNOBS, MIC, OLED_MODULE, OLED_SCREEN, OUTLINE, PADS, PICTURE, POWER_LED, SENSE_WINDOW,
  SHOULDER_KEYS, stepKnob,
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
 * The 313 Box drawn in lines: the outline of the board and every part where it sits (boxLayout.ts), the screen inside.
 * Pads and keys fill amber while they are pressed on the box.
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

  return (
    <svg
      class={'boxmodel' + (onHand ? ' hands' : '')}
      viewBox={`${PICTURE.x} ${PICTURE.y} ${PICTURE.width} ${PICTURE.height}`}
      role="group"
      aria-label="The 313 Box"
    >
      <path d={OUTLINE} class="bm-edge" />
      <rect x={OLED_MODULE.x} y={OLED_MODULE.y} width={OLED_MODULE.width} height={OLED_MODULE.height} rx="1.5" class="bm-line" />
      <Oled screen={live.screen ?? idleScreen(project)} splash={live.splash} {...OLED_SCREEN} />
      <rect x={SENSE_WINDOW.x} y={SENSE_WINDOW.y} width={SENSE_WINDOW.width} height={SENSE_WINDOW.height} rx="1" class="bm-edge" />
      <circle cx={POWER_LED.x} cy={POWER_LED.y} r="1.2" class="bm-edge" />
      <circle cx={MIC.x} cy={MIC.y} r="1.6" class="bm-edge" />
      <text x="16" y="82" class="bm-word">313 BOX</text>

      {SHOULDER_KEYS.map((k) => (
        <g key={k.name} class={onHand ? 'bm-touch' : ''} role={onHand ? 'button' : undefined} tabindex={onHand ? 0 : undefined}
          aria-label={onHand ? `${k.name} key` : undefined} {...keyHandlers(k.name)}>
          <rect x={k.x - 5} y={k.y - 3} width="10" height="6" class="bm-hit" />
          <rect x={k.x - 4.3} y={k.y - 1.8} width="8.6" height="3.6" rx="0.9" class={keyDown(k.name) ? 'bm-line bm-lit' : 'bm-line'} />
          <text x={k.x} y={k.y + 6} class="bm-label">{k.name}</text>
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
            <circle cx={k.x} cy={k.y} r="8" class="bm-hit" />
            <circle cx={k.x} cy={k.y} r="6.5" class="bm-line" />
            <line x1={k.x} y1={k.y} x2={k.x} y2={k.y - 5.5} transform={`rotate(${turn} ${k.x} ${k.y})`} class="bm-pointer" />
            <text x={k.x} y={k.y + 10.5} class="bm-label">{k.name}</text>
          </g>
        );
      })}

      {FACE_KEYS.map((k) => (
        <g key={k.name} class={onHand ? 'bm-touch' : ''} role={onHand ? 'button' : undefined} tabindex={onHand ? 0 : undefined}
          aria-label={onHand ? `${k.name} key` : undefined} {...keyHandlers(k.name)}>
          <circle cx={k.x} cy={k.y} r="4.6" class="bm-hit" />
          <circle cx={k.x} cy={k.y} r="3.4" class={keyDown(k.name) ? 'bm-line bm-lit' : 'bm-line'} />
          <text x={k.x < 65 ? k.x - 5.5 : k.x + 5.5} y={k.y + 0.8} class={'bm-label ' + (k.x < 65 ? 'bm-left' : 'bm-right')}>{k.name}</text>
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
            <rect x={spot.x - 4.1} y={spot.y - 3.3} width="8.2" height="6.6" rx="1" class={lit ? 'bm-line bm-lit' : 'bm-line'} />
          </g>
        );
      })}
    </svg>
  );
}
