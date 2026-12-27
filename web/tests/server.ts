import { http, HttpResponse } from 'msw';
import { setupServer } from 'msw/node';

const SCOPES = [
  'ops',
  'curation',
  'flags',
  'audit',
  'blocks',
  'devs',
  'health',
  'announcements',
  'usage',
];

// What the pages ask for whatever the test is about.
export const server = setupServer(
  http.post('*/v1/auth/renew', () => new HttpResponse(null, { status: 204 })),
  http.get('*/v1/public/ranking', () => HttpResponse.json([])),
  http.get('*/v1/public/chat', () => new HttpResponse(null, { status: 404 })),
  http.get('*/v1/ops/whatsapp', () => new HttpResponse(null, { status: 404 })),
  http.get('*/v1/staff/me', () => HttpResponse.json({ actor: 'owner', scopes: SCOPES })),
  http.get('*/v1/staff/session', () => HttpResponse.json({ allowed: false })),
  http.get('*/v1/me', () => HttpResponse.json({ chat: 'whatsapp:1@g.us', role: 'member' })),
  http.get('*/v1/config', () =>
    HttpResponse.json({ policy: 'open', dev_admin: false, commands: [], blocked: [] }),
  ),
);
