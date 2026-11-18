import { frameToPath, OLED_HEIGHT, OLED_WIDTH, renderFrame } from './oledRender';
import type { View } from './oledView';
import { framePath } from './splash';

/** The OLED picture. Draw it inside a box of any size: it scales to fit. While the boot animation plays, `splash` is its frame. */
export function Oled(props: { screen: View; splash?: Uint8Array | null; x: number; y: number; width: number; height: number }) {
  const { screen, splash } = props;
  return (
    <svg x={props.x} y={props.y} width={props.width} height={props.height} viewBox={`0 0 ${OLED_WIDTH} ${OLED_HEIGHT}`} aria-hidden="true">
      <rect width={OLED_WIDTH} height={OLED_HEIGHT} class="oled-glass" />
      <path class="oled-ink" d={splash ? framePath(splash) : frameToPath(renderFrame(screen))} />
    </svg>
  );
}
