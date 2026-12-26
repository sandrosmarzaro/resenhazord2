import { screen } from '@testing-library/react';
import { http, HttpResponse, type JsonBodyType } from 'msw';
import { open } from './open.js';
import { server } from './server.js';

const platformsAnswer = (body: JsonBodyType, status = 200) =>
  server.use(http.get('*/v1/ops/platforms', () => HttpResponse.json(body, { status })));

describe('ops', () => {
  it('shows the owner each platform', async () => {
    platformsAnswer([
      { name: 'whatsapp', status: 'up' },
      { name: 'matrix', status: 'failed' },
    ]);

    open('/ops');

    const items = await screen.findAllByRole('listitem');
    expect(items.map((item) => item.textContent)).toEqual(['WhatsApp no ar', 'matrix fora do ar']);
  });

  it('says when there is no platform', async () => {
    platformsAnswer([]);

    open('/ops');

    expect(await screen.findByText('Nenhuma plataforma configurada.')).toBeTruthy();
  });

  it('sends anyone without an owner session through Cloudflare', async () => {
    platformsAnswer({}, 401);

    open('/ops');

    const link = await screen.findByRole('link', { name: 'Entrar pela Cloudflare' });
    expect(link.getAttribute('href')).toBe(`${window.location.origin}/v1/owner/session`);
  });

  it('says so when the API is down', async () => {
    platformsAnswer({}, 503);

    open('/ops');

    expect(await screen.findByText('O painel não respondeu')).toBeTruthy();
    const retry = screen.getByRole('link', { name: 'Tentar de novo' });
    expect(retry.getAttribute('href')).toBe('/ops');
  });
});
