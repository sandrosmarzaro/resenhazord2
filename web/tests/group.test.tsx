import { screen } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { http, HttpResponse } from 'msw';
import { open } from './open.js';
import { server } from './server.js';

const meAnswers = (status: number) =>
  server.use(http.get('*/v1/me', () => new HttpResponse(null, { status })));

describe('group', () => {
  it('sends a visitor without a session to the login', async () => {
    meAnswers(401);

    open('/panel');

    expect(await screen.findByText(',login')).toBeTruthy();
    expect(window.location.pathname).toBe('/login');
  });

  it('says so when the API is down', async () => {
    meAnswers(503);

    open('/panel');

    expect(await screen.findByText('O painel não respondeu')).toBeTruthy();
  });

  it.each([
    [204, 'O painel dos seus grupos'],
    [503, 'O painel não respondeu'],
  ])('answers a logout that got %i with "%s"', async (status, heading) => {
    server.use(
      http.get('*/v1/me', () => HttpResponse.json({ chat: 'discord:1', role: 'member' })),
      http.post('*/v1/auth/logout', () => new HttpResponse(null, { status })),
    );
    open('/panel');

    await userEvent.click(await screen.findByRole('button', { name: 'Sair' }));

    expect(await screen.findByRole('heading', { name: heading })).toBeTruthy();
  });

  it('knows an address that does not exist', async () => {
    open('/nada');

    expect(await screen.findByText('Não tem nada aqui')).toBeTruthy();
  });
});
