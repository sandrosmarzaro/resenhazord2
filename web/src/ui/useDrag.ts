import { useRef, useState, type PointerEvent } from 'react';

/** Moves a window by its title bar, with the mouse only, so a finger still scrolls the page. */
export function useDrag(enabled: boolean) {
  const [offset, setOffset] = useState({ x: 0, y: 0 });
  const grabbed = useRef<{ x: number; y: number } | null>(null);
  const release = () => {
    grabbed.current = null;
  };

  const handlers = {
    onPointerDown(event: PointerEvent<HTMLElement>) {
      const onControl = event.target instanceof Element && event.target.closest('button, a');
      if (!enabled || onControl || event.pointerType !== 'mouse') return;
      grabbed.current = { x: event.clientX - offset.x, y: event.clientY - offset.y };
      event.currentTarget.setPointerCapture(event.pointerId);
    },
    onPointerMove({ clientX, clientY }: PointerEvent<HTMLElement>) {
      if (!grabbed.current) return;
      // The bar stays under the pointer, so keeping the pointer inside keeps the bar in reach.
      const x = Math.min(Math.max(clientX, 0), window.innerWidth);
      const y = Math.min(Math.max(clientY, 0), window.innerHeight);
      setOffset({ x: x - grabbed.current.x, y: y - grabbed.current.y });
    },
    onPointerUp: release,
    onPointerCancel: release,
  };
  // Unmoved it has no style: the policy refuses one written in the HTML.
  const moved = offset.x !== 0 || offset.y !== 0;
  return { translate: moved ? `${offset.x}px ${offset.y}px` : undefined, handlers };
}
