import { starter, STARTER_MY_BOX } from '../src/project/starter';
import type { MissionState } from '../src/missions/missions';

/** A fresh team's state: nothing done yet. Tests change only the part they care about. */
export function freshState(over: Partial<MissionState> = {}): MissionState {
  return {
    project: starter(),
    starter: starter(),
    code: STARTER_MY_BOX,
    starterCode: STARTER_MY_BOX,
    padsSeen: [],
    knobMoved: false,
    sensorMoved: false,
    sensors: null,               // an older box: which sensors it has is not known
    savedToBox: false, demoSaved: false,
    hookRan: false,
    aiAnswersUsed: 0,
    ...over,
  };
}

/** Every element in a rendered tree, for components without hooks: function components are called, so their
 *  elements are included. Lets tests check labels and handlers without a browser DOM. */
export function elements(node: unknown): { type: unknown; props: Record<string, unknown> }[] {
  if (node === null || node === undefined || typeof node !== 'object') return [];
  if (Array.isArray(node)) return node.flatMap(elements);
  const v = node as { type: unknown; props: Record<string, unknown> };
  if (typeof v.type === 'function') return elements((v.type as (p: unknown) => unknown)(v.props));
  return [v, ...elements(v.props?.children)];
}

/** All text inside an element, joined. */
export function textIn(node: unknown): string {
  if (node === null || node === undefined || typeof node === 'boolean') return '';
  if (typeof node === 'string' || typeof node === 'number') return String(node);
  if (Array.isArray(node)) return node.map(textIn).join('');
  const v = node as { type: unknown; props: Record<string, unknown> };
  if (typeof v.type === 'function') return textIn((v.type as (p: unknown) => unknown)(v.props));
  return textIn(v.props?.children);
}
