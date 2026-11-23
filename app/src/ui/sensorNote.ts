import { lacksSensor, type Sensor } from '../project/sensors';

/** The one line the Moves or Hand section shows when the box said it has no such sensor, or null. */
export function sensorNote(sensors: Sensor[] | null, sensor: Sensor): string | null {
  return lacksSensor(sensors, sensor)
    ? `This box has no ${sensor} sensor, so the settings here will not do anything on it.`
    : null;
}
