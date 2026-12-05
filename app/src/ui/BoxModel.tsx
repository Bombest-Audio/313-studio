import { useEffect, useRef } from 'preact/hooks';
import type { Project } from '../project/types';
import type { Hand } from '../serial/link';
import {
  dragKnob, FACE_KEYS, FLASH_SPOT, KNOBS, MIC, OLED_MODULE, OLED_SCREEN, OUTLINE, PADS, PICTURE, POWER_LED, SENSE_WINDOW,
  SHOULDER_KEYS, stepKnob,
} from './boxLayout';
import { KNOB_IDS, knobLabel, knobWords } from './knobLabel';
import { FLASH_MS, freshFlash, type Live } from './live';
import { Oled } from './Oled';
import { idleScreen } from './oledView';
import { padForCode, PadKeys } from './padKeys';

const KNOB_SWEEP_DEGREES = 270;

type Source = 'pointer' | 'key' | 'letter';        // a mouse or finger, Enter or Space on a focused part, a letter key
const SOURCES: Source[] = ['pointer', 'key', 'letter'];

/** Press or let go of one part, once. `held` remembers what holds what down between renders, so a release always matches
 *  its press. A part held in two ways stays down until both let go. */
export function hold(held: Set<string>, id: string, source: Source, on: boolean, send: (on: boolean) => void) {
  const mine = `${source} ${id}`;
  if (on === held.has(mine)) return;
  const alone = !SOURCES.some((other) => other !== source && held.has(`${other} ${id}`));
  if (on) held.add(mine);
  else held.delete(mine);
  if (alone) send(on);
}

/** Props that make an element press like a finger: down on press, up on release, and up again if the press is lost. */
function pressable(held: Set<string>, id: string, send: (on: boolean) => void) {
  const set = (source: Source, on: boolean) => hold(held, id, source, on, send);
  return {
    onPointerDown: (e: PointerEvent) => {
      (e.currentTarget as Element).setPointerCapture?.(e.pointerId);
      set('pointer', true);
    },
    onPointerUp: () => set('pointer', false),
    onPointerCancel: () => set('pointer', false),
    onLostPointerCapture: () => set('pointer', false),
    onKeyDown: (e: KeyboardEvent) => {
      if (e.key !== 'Enter' && e.key !== ' ') return;
      e.preventDefault();
      if (!e.repeat) set('key', true);
    },
    onKeyUp: (e: KeyboardEvent) => {
      if (e.key === 'Enter' || e.key === ' ') set('key', false);
    },
    onBlur: () => set('key', false),
  };
}

/** While the picture can be pressed, the letter keys press its pads (padKeys.ts). */
function usePadKeys(held: Set<string>, onHand: ((hand: Hand) => void) | undefined) {
  const send = useRef(onHand);
  send.current = onHand;
  const playable = !!onHand;
  useEffect(() => {
    if (!playable) return;
    const keys = new PadKeys((n, on) => hold(held, 'pad ' + n, 'letter', on, () => send.current?.({ pad: n, on })));
    let clicked: Element | null = null;
    const pointer = (e: PointerEvent) => { clicked = (e.target as Element | null)?.closest?.('.bm-touch[role="button"]') ?? null; };
    const down = (e: KeyboardEvent) => {
      if (e.key === 'Tab') clicked = null;
      // Chrome would draw its keyboard ring on the pad clicked last, as soon as a letter key plays another one.
      else if (clicked && clicked === document.activeElement && padForCode(e.code) !== null) (clicked as SVGElement).blur();
      keys.keyDown(e);
    };
    const up = (e: KeyboardEvent) => keys.keyUp(e);
    const letGo = () => keys.releaseAll();
    addEventListener('pointerdown', pointer);
    addEventListener('keydown', down);
    addEventListener('keyup', up);
    addEventListener('blur', letGo);
    document.addEventListener('visibilitychange', letGo);
    return () => {
      letGo();
      removeEventListener('pointerdown', pointer);
      removeEventListener('keydown', down);
      removeEventListener('keyup', up);
      removeEventListener('blur', letGo);
      document.removeEventListener('visibilitychange', letGo);
    };
  }, [playable]);
}

/**
 * The 313 Box drawn in lines: the outline of the board and every part where it sits (boxLayout.ts), the screen inside.
 * Pads and keys fill amber while they are pressed on the box.
 * With `onHand` (the pretend box) pads, keys and knobs can be pressed and turned here, and the letter keys play the pads.
 * Without it a pad click plays its sound.
 */
export function BoxModel(props: { project: Project; live: Live; onPad: (n: number) => void; onHand?: (hand: Hand) => void }) {
  const { project, live, onHand } = props;
  const keyDown = (name: string) => live.keys.includes(name);
  const held = useRef(new Set<string>());
  usePadKeys(held.current, onHand);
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
      <g aria-label="313 mark">
        <path
          d="M58.46 43.64H57.33V47.86H58.46 M61.78 43.64H63.78 M66.21 43.64H68.21 M71.54 43.64H72.67V47.86H71.54 M61.78 47.86H63.78 M66.21 47.86H68.21"
          fill="none" stroke="var(--dim)" stroke-width="0.35" stroke-linejoin="miter"
        />
        <text x="65" y="49" textLength="12.48" lengthAdjust="spacingAndGlyphs" class="bm-word">313</text>
      </g>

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
        const mapping = project.knobs?.[KNOB_IDS[i]];
        const words = knobWords(i, mapping);
        // The label keeps the name printed on the board; the number and the job are said with the value.
        const turnable = onHand
          ? { role: 'slider' as const, tabindex: 0, 'aria-valuemin': 0, 'aria-valuemax': 100, 'aria-valuenow': percent, 'aria-valuetext': `${words}, ${percent}%`, 'aria-label': `${k.name} knob`, class: 'bm-touch bm-turn' }
          : { role: 'img' as const, 'aria-label': `${k.name} knob ${percent}%, ${words}` };
        return (
          <g key={k.name} {...turnable} {...knobHandlers(i)}>
            <circle cx={k.x} cy={k.y} r="8" class="bm-hit" />
            <circle cx={k.x} cy={k.y} r="6.5" class="bm-line" />
            <line x1={k.x} y1={k.y} x2={k.x} y2={k.y - 5.5} transform={`rotate(${turn} ${k.x} ${k.y})`} class="bm-pointer" />
            <text x={k.x} y={k.y + 10.5} class="bm-label">{knobLabel(i, mapping)}</text>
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

      {freshFlash(live.flash) && live.flash && (
        // Keyed by the press, so the fade starts again on every one. The "Last thing you did" card says it in words.
        <text key={live.flash.id} x={FLASH_SPOT.x} y={FLASH_SPOT.y} class="bm-flash" aria-hidden="true"
          style={{ animationDuration: `${FLASH_MS}ms` }}>{live.flash.name.toUpperCase()}</text>
      )}

      {PADS.map((spot, n) => {
        const sound = project.pads[n];
        const label = `Pad ${n + 1}: ${sound ?? 'empty'}`;
        const lit = live.lit.includes(n);
        return (
          <g key={n} class="bm-touch" role="button" tabindex={0} aria-label={label} {...padHandlers(n)}>
            <title>{label}</title>
            <rect x={spot.x - 4.6} y={spot.y - 3.8} width="9.2" height="7.6" class="bm-hit" />
            <rect x={spot.x - 4.1} y={spot.y - 3.3} width="8.2" height="6.6" rx="1" class={lit ? 'bm-line bm-lit' : 'bm-line'} />
            <text x={spot.x} y={spot.y + 0.9} class="bm-label" aria-hidden="true" style={lit ? { fill: 'var(--ink)' } : undefined}>{n + 1}</text>
          </g>
        );
      })}
    </svg>
  );
}
