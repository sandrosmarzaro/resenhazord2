import { redirect } from 'react-router';

/** Where to go when the API refuses to answer about the group: no session, or no group yet. */
export function wayIn({ status }: Response) {
  if (status === 401) return redirect('/login');
  if (status === 409) return redirect('/panel/groups');
  return undefined;
}
