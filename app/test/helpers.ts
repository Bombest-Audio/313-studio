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
    savedToBox: false,
    hookRan: false,
    aiAnswersUsed: 0,
    ...over,
  };
}
