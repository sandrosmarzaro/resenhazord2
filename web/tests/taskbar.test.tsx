import { act, screen, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { http, HttpResponse } from 'msw';
import { open } from './open.js';
import { server } from './server.js';

const start = () => screen.findByRole('button', { name: 'Iniciar' });
const administration = () => screen.queryByRole('link', { name: 'Administração' });

describe('taskbar', () => {
  beforeEach(() => {
    server.use(
      http.get('*/v1/public/ranking', () => HttpResponse.json([])),
      http.get('*/v1/ops/platforms', () => HttpResponse.json([])),
    );
  });

  it('keeps the administration inside the start menu', async () => {
    open('/');
    const button = await start();
    expect(administration()).toBeNull();

    await userEvent.click(button);
    await userEvent.click(administration()!);

    expect(await screen.findByRole('heading', { name: 'Plataformas' })).toBeTruthy();
    expect(button.getAttribute('aria-expanded')).toBe('false');
    expect(administration()!.getAttribute('aria-current')).toBe('page');
  });

  it.each([
    ['Escape', () => userEvent.keyboard('{Escape}')],
    ['a click elsewhere', () => userEvent.click(document.body)],
    ['a second click', async () => userEvent.click(await start())],
  ])('closes the start menu with %s', async (_case, leave) => {
    open('/');
    await userEvent.click(await start());
    expect(administration()).toBeTruthy();

    await leave();

    expect(administration()).toBeNull();
  });

  it('gives the focus back to the button on Escape', async () => {
    open('/');
    await userEvent.click(await start());
    await userEvent.tab();

    await userEvent.keyboard('{Escape}');

    expect(document.activeElement).toBe(await start());
  });

  it('keeps the start menu open while someone walks through it', async () => {
    open('/');
    await userEvent.click(await start());

    await userEvent.tab();
    await userEvent.keyboard('a');

    expect(administration()).toBeTruthy();
  });

  it('says when a page is on its way', async () => {
    let answer = () => {};
    const waiting = new Promise<void>((resolve) => {
      answer = resolve;
    });
    server.use(
      http.get('*/v1/me', async () => {
        await waiting;
        return new HttpResponse(null, { status: 401 });
      }),
    );
    open('/');

    await userEvent.click(await screen.findByRole('link', { name: 'Entra no painel' }));
    expect(await screen.findByRole('status', { name: 'Carregando' })).toBeTruthy();
    answer();

    await screen.findByRole('heading', { name: 'O painel dos seus grupos' });
    expect(screen.queryByRole('status', { name: 'Carregando' })).toBeNull();
  });

  it('tells the time, and keeps telling it', async () => {
    vi.useFakeTimers({ shouldAdvanceTime: true, now: new Date(2026, 11, 26, 16, 20) });
    onTestFinished(() => void vi.useRealTimers());
    open('/');
    const taskbar = within(await screen.findByRole('navigation', { name: 'Barra de tarefas' }));
    expect(taskbar.getByText('16:20')).toBeTruthy();

    act(() => void vi.advanceTimersByTime(60_000));

    expect(taskbar.getByText('16:21')).toBeTruthy();
  });
});
