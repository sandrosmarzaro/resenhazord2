import { screen, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { http, HttpResponse } from 'msw';
import { open } from './open.js';
import { server } from './server.js';

const menu = async () => within(await screen.findByRole('navigation', { name: 'Painel' }));

describe('sections', () => {
  it.each(['/panel/stats', '/panel/suggest'])('lead back from %s to the home', async (page) => {
    server.use(
      http.get('*/v1/stats', () => HttpResponse.json([])),
      http.get('*/v1/commands', () => HttpResponse.json([])),
      http.get('*/v1/public/ranking', () => HttpResponse.json([])),
    );
    open(page);
    const links = await menu();
    expect(links.getByRole('link', { current: 'page' }).getAttribute('href')).toBe(page);

    await userEvent.click(screen.getByRole('link', { name: 'Fechar' }));

    expect(await screen.findByRole('link', { name: 'Entrar no painel' })).toBeTruthy();
  });

  it('lead the owner from one page to another', async () => {
    server.use(
      http.get('*/v1/ops/platforms', () => HttpResponse.json([])),
      http.get('*/v1/ops/dlq', () => HttpResponse.json([])),
    );
    open('/ops');

    await userEvent.click((await menu()).getByRole('link', { name: 'Falhas' }));

    expect(await screen.findByRole('heading', { name: 'Comandos que falharam' })).toBeTruthy();
    expect((await menu()).getByRole('link', { current: 'page' }).textContent).toBe('Falhas');
  });

  it('are not offered to who is not the owner', async () => {
    server.use(http.get('*/v1/ops/platforms', () => new HttpResponse(null, { status: 401 })));

    open('/ops');

    await screen.findByRole('heading', { name: 'Só para o dono' });
    expect(screen.queryByRole('navigation', { name: 'Painel' })).toBeNull();
  });

  it('give the login page a way back', async () => {
    open('/login');

    const back = await screen.findByRole('link', { name: 'Voltar ao início' });
    expect(back.getAttribute('href')).toBe('/');
  });
});
