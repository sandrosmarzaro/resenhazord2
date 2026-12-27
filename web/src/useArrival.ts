import { useEffect, useRef } from 'react';
import { useLocation, useNavigationType } from 'react-router';

/** Starts each new page at its top, with the keyboard and the screen reader in it. */
export function useArrival() {
  const main = useRef<HTMLElement>(null);
  const { pathname } = useLocation();
  const kind = useNavigationType();
  const before = useRef(pathname);
  useEffect(() => {
    if (before.current === pathname) return;
    before.current = pathname;
    main.current?.focus({ preventScroll: true });
    // Going back, the browser returns to where the person was.
    if (kind !== 'POP') window.scrollTo(0, 0);
  }, [pathname, kind]);
  return main;
}
