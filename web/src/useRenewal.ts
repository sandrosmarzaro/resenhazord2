import { useEffect } from 'react';
import { useRevalidator } from 'react-router';
import { api } from './api/client.js';

// Three tries fit in the 15 minutes of a cookie, so one failure doesn't end the session.
export const RENEWAL_INTERVAL_MS = 5 * 60 * 1000;

export function useRenewal() {
  const { revalidate } = useRevalidator();

  useEffect(() => {
    // Leaving the page drops a renewal in flight, so it can't bring back a closed session.
    const leaving = new AbortController();
    const renew = async () => {
      const answer = await api
        .POST('/v1/auth/renew', { signal: leaving.signal })
        .catch(() => undefined);
      // Nobody could confirm the role. The current cookie holds until the next try.
      if (!answer || answer.response.status >= 500) return;
      await revalidate();
    };
    // Also on opening: reloading the page restarts the interval.
    void renew();
    const timer = setInterval(() => void renew(), RENEWAL_INTERVAL_MS);
    return () => {
      clearInterval(timer);
      leaving.abort();
    };
  }, [revalidate]);
}
