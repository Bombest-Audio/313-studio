/** Built-in input capabilities reported by the box. Null means an older box or no report yet. */
export type Sensor = 'motion' | 'hand';

export function lacksSensor(sensors: readonly Sensor[] | null, sensor: Sensor): boolean {
  return sensors !== null && !sensors.includes(sensor);
}
