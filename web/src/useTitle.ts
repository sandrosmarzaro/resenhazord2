import { useEffect } from 'react';

/** The tab says which screen it is on. */
export function useTitle(title: string) {
  useEffect(() => {
    document.title = title;
  }, [title]);
}
