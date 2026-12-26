import { http, HttpResponse } from 'msw';
import { setupServer } from 'msw/node';

// The home reads the ranking, the owner's first page asks about WhatsApp, and the group page renews the session and reads the config,
// whatever the test is about.
export const server = setupServer(
  http.post('*/v1/auth/renew', () => new HttpResponse(null, { status: 204 })),
  http.get('*/v1/public/ranking', () => HttpResponse.json([])),
  http.get('*/v1/ops/whatsapp', () => new HttpResponse(null, { status: 404 })),
  http.get('*/v1/me', () => HttpResponse.json({ chat: 'whatsapp:1@g.us', role: 'member' })),
  http.get('*/v1/config', () =>
    HttpResponse.json({ policy: 'open', dev_admin: false, commands: [], blocked: [] }),
  ),
);
