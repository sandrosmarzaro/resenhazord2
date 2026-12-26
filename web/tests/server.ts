import { http, HttpResponse } from 'msw';
import { setupServer } from 'msw/node';

// The group page renews the session and reads the config, whatever the test is about.
export const server = setupServer(
  http.post('*/v1/auth/renew', () => new HttpResponse(null, { status: 204 })),
  http.get('*/v1/config', () =>
    HttpResponse.json({ policy: 'open', dev_admin: false, commands: [], blocked: [] }),
  ),
);
