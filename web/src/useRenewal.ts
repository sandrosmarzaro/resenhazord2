import { useEffect } from 'react';
import { useNavigation, useRevalidator } from 'react-router';
import { api } from './api/client.js';

// Two tries fit in the 15 minutes of a cookie, so one failure doesn't end the session.
export const RENEWAL_INTERVAL_MS = 5 * 60 * 1000;

export function useRenewal(address: '/v1/auth/renew' | '/v1/staff/session' = '/v1/auth/renew') {
  const { revalidate } = useRevalidator();
  const staying = useNavigation().state === 'idle';

  useEffect(() => {
    if (!staying) return;
    // The click on logout drops a renewal in flight, so it can't bring back the session.
    const leaving = new AbortController();
    const renew = async () => {
      const answer = await api.POST(address, { signal: leaving.signal }).catch(() => undefined);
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
  }, [address, revalidate, staying]);
}
