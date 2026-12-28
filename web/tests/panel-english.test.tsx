import { screen, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { http, HttpResponse } from 'msw';
import type { components } from '../src/api/schema.js';
import { open } from './open.js';
import { server } from './server.js';

type Config = components['schemas']['ConfigResponse'];

const state = { category: 'info' as const, enabled: true, overridden: false };
const config: Config = {
  policy: 'open',
  dev_admin: false,
  commands: [
    { ...state, name: 'placar', description: 'Mostra o *placar*', nsfw: false, overridden: true },
    { ...state, name: 'hentai', description: 'Manda um *hentai*', nsfw: true },
  ],
  blocked: ['5511888880000@s.whatsapp.net'],
};

const answerTo = (role: 'admin' | 'member') =>
  server.use(
    http.get('*/v1/me', () => HttpResponse.json({ chat: 'whatsapp:1@g.us', role })),
    http.get('*/v1/config', () => HttpResponse.json(config)),
  );

beforeEach(() => localStorage.setItem('language', 'en'));
afterEach(() => localStorage.clear());

describe('the group panel in English', () => {
  it('keeps its address when the language changes', async () => {
    localStorage.setItem('language', 'pt');
    answerTo('admin');
    open('/panel');

    await userEvent.click(await screen.findByRole('button', { name: 'PT, idioma: português' }));
    await userEvent.click(screen.getByRole('button', { name: /English/ }));

    expect(await screen.findByText('WhatsApp group, as an admin.')).toBeTruthy();
    expect(screen.getByText('2 of 2 commands on')).toBeTruthy();
    expect(screen.getByRole('link', { name: 'Switch groups' })).toBeTruthy();
    expect(window.location.pathname).toBe('/panel');
    expect(document.documentElement.lang).toBe('en-US');
  });

  it('shows the commands by their English names, found by either one', async () => {
    answerTo('admin');
    open('/panel');

    const commands = await screen.findByRole('list', { name: 'Information' });
    expect(within(commands).getByRole('switch', { name: ',score' })).toBeTruthy();
    expect(screen.getByRole('button', { name: 'Put ,score back to the default' })).toBeTruthy();

    await userEvent.type(screen.getByLabelText('Search for a command'), 'placar');

    expect(screen.getByRole('switch', { name: ',score' })).toBeTruthy();
    expect(screen.queryByRole('switch', { name: ',hentai' })).toBeNull();
  });

  it('says in which language a description without a translation is', async () => {
    answerTo('member');
    open('/panel');

    const description = await screen.findByText('Manda um hentai');

    expect(description.getAttribute('lang')).toBe('pt-BR');
    expect(screen.getByText(/Only an admin of the group/)).toBeTruthy();
  });

  it('counts what the group uses', async () => {
    server.use(http.get('*/v1/stats', () => HttpResponse.json([{ name: 'placar', count: 1234 }])));
    open('/panel/stats?days=7');

    const ranking = await screen.findByRole('list', { name: '1,234 commands' });
    expect(within(ranking).getByText(',score')).toBeTruthy();
    expect(screen.getByRole('link', { name: 'Last 7 days', current: 'page' })).toBeTruthy();
    expect(screen.getByRole('link', { name: 'All time' })).toBeTruthy();
  });

  it('chooses a group, and says why when it could not', async () => {
    server.use(
      http.get('*/v1/me', () => new HttpResponse(null, { status: 409 })),
      http.get('*/v1/groups', () =>
        HttpResponse.json([{ chat: 'telegram:-1', name: '', role: 'dev' }]),
      ),
      http.post('*/v1/auth/group', () => new HttpResponse(null, { status: 404 })),
    );
    open('/panel/groups');

    expect(await screen.findByText('You are a dev of the bot')).toBeTruthy();
    await userEvent.click(screen.getByRole('button', { name: 'Open Telegram group' }));

    expect(await screen.findByText('You are no longer in that group.')).toBeTruthy();
    await userEvent.click(screen.getByRole('link', { name: 'Most used' }));
    const refusal = screen.getByRole('alertdialog', { name: 'Group panel' });
    expect(within(refusal).getByRole('button', { name: 'Close' })).toBeTruthy();
  });

  it('takes a suggestion, and words a refusal', async () => {
    let status = 204;
    server.use(
      http.get('*/v1/commands', () => HttpResponse.json(['placar'])),
      http.post('*/v1/suggestions', () => new HttpResponse(null, { status })),
    );
    open('/panel/suggest');
    const asked = await screen.findByLabelText('When someone asks');
    expect(asked.getAttribute('placeholder')).toBe('play some rock');
    const runs = screen.getByLabelText<HTMLInputElement>('The bot runs');
    expect(runs.placeholder).toBe(',music rock');
    expect(runs.list?.options[0]?.value).toBe(',score');
    const suggest = async () => {
      await userEvent.type(await screen.findByLabelText('When someone asks'), 'quem ganhou?');
      await userEvent.type(screen.getByLabelText('The bot runs'), ',placar');
      await userEvent.click(screen.getByRole('button', { name: 'Send' }));
    };

    await suggest();
    expect(await screen.findByText(/the bot learns/)).toBeTruthy();

    status = 500;
    await suggest();
    expect(await screen.findByText('It did not work. Try again.')).toBeTruthy();
  });
});
