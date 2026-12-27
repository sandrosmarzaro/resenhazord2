import { icons, palette, type IconName } from './icons.js';
import Pixels from './Pixels.js';

export default function Icon({ name, size = 20 }: { name: IconName; size?: number }) {
  return (
    <svg
      className="icon"
      width={size}
      height={size}
      viewBox="0 0 16 16"
      shapeRendering="crispEdges"
      aria-hidden
    >
      <Pixels rows={icons[name]} palette={palette} />
    </svg>
  );
}
