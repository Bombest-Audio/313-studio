/** Built-in input capabilities reported by the box. Null means an older box or no report yet. */
export type Sensor = 'motion' | 'hand';

export function lacksSensor(sensors: readonly Sensor[] | null, sensor: Sensor): boolean {
  return sensors !== null && !sensors.includes(sensor);
}

/** A box that said it has neither built-in sensor, like the ones at this event (and the virtual box). Those have no mic
 *  and no batteries either. The box does not report those two, so the pages that mention them ask this. */
export function hasNoSensors(sensors: readonly Sensor[] | null): boolean {
  return lacksSensor(sensors, 'motion') && lacksSensor(sensors, 'hand');
}
