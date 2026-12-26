import { useEffect } from 'react';
import { useLocation, useRevalidator } from 'react-router';

// A second link pasted in the same tab only changes the hash, which runs no loader. It is
// heard from the layout, because an API error takes the login page off the screen.
export function useLoginLink() {
  const { pathname } = useLocation();
  const { revalidate } = useRevalidator();

  useEffect(() => {
    if (pathname !== '/login') return;
    const takeLink = () => void revalidate();
    window.addEventListener('hashchange', takeLink);
    return () => window.removeEventListener('hashchange', takeLink);
  }, [pathname, revalidate]);
}
