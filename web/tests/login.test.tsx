import { screen, waitFor } from '@testing-library/react';
import { http, HttpResponse } from 'msw';
import { open } from './open.js';
import { server } from './server.js';

const EMPTY = { status: 204 };

function exchangeAnswers(status: number) {
  const tokens: unknown[] = [];
  server.use(
    http.post('*/v1/auth/exchange', async ({ request }) => {
      tokens.push(await request.json());
      return new HttpResponse(null, { status });
    }),
  );
  return tokens;
}

describe('login', () => {
  it('trades the link for a session and opens the group', async () => {
    const tokens = exchangeAnswers(EMPTY.status);
    server.use(
      http.get('*/v1/me', () => HttpResponse.json({ chat: 'whatsapp:1@g.us', role: 'admin' })),
    );

    open('/login#t=abc');

    expect(await screen.findByText('Grupo do WhatsApp, como admin.')).toBeTruthy();
    expect(tokens).toEqual([{ token: 'abc' }]);
  });

  it.each([401, 422])('asks for a new link when the API answers %i', async (status) => {
    exchangeAnswers(status);

    open('/login#t=used');

    expect(await screen.findByRole('heading', { name: 'Esse link já era' })).toBeTruthy();
    expect(window.location.href).not.toContain('used');
  });

  it('asks someone who tried too often to wait', async () => {
    exchangeAnswers(429);

    open('/login#t=abc');

    expect(await screen.findByRole('heading', { name: 'Calma aí' })).toBeTruthy();
  });

  it('explains how to get a link', async () => {
    open('/login');

    expect(await screen.findByText(',login')).toBeTruthy();
    expect(screen.getByText('No WhatsApp')).toBeTruthy();
    expect(screen.getByText('/login')).toBeTruthy();
  });

  it('takes a new link pasted in the same tab', async () => {
    const tokens = exchangeAnswers(401);
    open('/login');
    await screen.findByText('O painel dos seus grupos');

    window.location.hash = '#t=second';

    await waitFor(() => expect(tokens).toEqual([{ token: 'second' }]));
    expect(await screen.findByText('Esse link já era')).toBeTruthy();
  });

  it('says so when the API is down', async () => {
    exchangeAnswers(503);

    open('/login#t=abc');

    expect(await screen.findByText('O painel não respondeu')).toBeTruthy();
  });

  it('takes a new link pasted after the API was down', async () => {
    exchangeAnswers(503);
    open('/login#t=abc');
    await screen.findByText('O painel não respondeu');
    const tokens = exchangeAnswers(401);

    window.location.hash = '#t=second';

    expect(await screen.findByText('Esse link já era')).toBeTruthy();
    expect(tokens).toEqual([{ token: 'second' }]);
  });
});
