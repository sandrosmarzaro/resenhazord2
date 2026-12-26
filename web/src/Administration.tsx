import { Outlet, useRouteLoaderData } from 'react-router';
import { api } from './api/client.js';
import { useRenewal } from './useRenewal.js';

export const ADMINISTRATION = 'administration';

/** Who is in the administration, and what they may do. Each page's own request says who is out. */
export async function administrationLoader() {
  const answer = await api.GET('/v1/staff/me').catch(() => undefined);
  return answer?.data ?? null;
}

export const useStaff = () =>
  useRouteLoaderData<typeof administrationLoader>(ADMINISTRATION) ?? undefined;

function DevRenewal() {
  useRenewal('/v1/staff/session');
  return null;
}

export default function Administration() {
  const staff = useStaff();
  return (
    <>
      {/* The owner renews through Cloudflare. */}
      {staff && staff.actor !== 'owner' && <DevRenewal />}
      <Outlet />
    </>
  );
}
