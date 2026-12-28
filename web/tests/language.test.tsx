import { screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { http, HttpResponse } from 'msw';
import { open } from './open.js';
import { server } from './server.js';

const browser = (language: string) => {
  const asked = vi.spyOn(navigator, 'language', 'get').mockReturnValue(language);
  onTestFinished(() => asked.mockRestore());
};
const picker = (name = 'PT, idioma: português') => screen.findByRole('button', { name });
const offer = () => screen.queryByText(/This site is also in English|Este site também existe/);

beforeEach(() => {
  Element.prototype.scrollTo = vi.fn();
  server.use(
    http.get('*/v1/public/ranking', () => HttpResponse.json([{ name: 'placar', count: 1234 }])),
    http.get('*/v1/public/chat', () => HttpResponse.json({ site_key: 'site' })),
  );
});
afterEach(() => localStorage.clear());

describe('choosing the language', () => {
  it('leads to the same page in the other one, and is remembered', async () => {
    browser('pt-BR');
    open('/commands/figurinha');

    await userEvent.click(await picker());
    await userEvent.click(screen.getByRole('button', { name: /English/ }));

    await screen.findByRole('heading', { name: 'Make stickers from photos, GIFs and videos' });
    expect(window.location.pathname).toBe('/en/commands/sticker');
    expect(document.documentElement.lang).toBe('en-US');
    expect(localStorage.getItem('language')).toBe('en');
    expect(screen.getByRole('button', { name: 'Start' })).toBeTruthy();
  });

  it('stays where it is when nothing changes', async () => {
    browser('pt-BR');
    open('/commands');

    await userEvent.click(await picker());
    await userEvent.click(screen.getByRole('button', { name: /Português/ }));

    expect(window.location.pathname).toBe('/commands');
    expect(screen.queryByRole('button', { name: /English/ })).toBeNull();
  });

  it.each([
    ['Escape', () => userEvent.keyboard('{Escape}')],
    ['a click elsewhere', () => userEvent.click(document.body)],
  ])('is given up with %s', async (_case, leave) => {
    browser('pt-BR');
    open('/commands');
    await userEvent.click(await picker());

    await leave();

    expect(screen.queryByRole('button', { name: /English/ })).toBeNull();
    await userEvent.keyboard('{Escape}');
  });

  it('translates the login, whose address is one', async () => {
    browser('pt-BR');
    open('/login');

    await userEvent.click(await picker());
    await userEvent.click(screen.getByRole('button', { name: /English/ }));

    await screen.findByRole('heading', { name: 'The panel of your groups' });
    expect(window.location.pathname).toBe('/login');
  });

  it('works in a browser that stores nothing', async () => {
    browser('en-US');
    const refuse = () => {
      throw new DOMException('Denied', 'SecurityError');
    };
    const read = vi.spyOn(Storage.prototype, 'getItem').mockImplementation(refuse);
    const write = vi.spyOn(Storage.prototype, 'setItem').mockImplementation(refuse);
    onTestFinished(() => {
      read.mockRestore();
      write.mockRestore();
    });
    open('/commands');

    await userEvent.click(await screen.findByRole('button', { name: 'Read it in English' }));

    await screen.findByRole('heading', { name: 'Every command of the bot' });
    expect(offer()).toBeNull();
  });

  it('is not offered where there is only Portuguese', async () => {
    server.use(
      http.get('*/v1/ops/platforms', () => new HttpResponse(null, { status: 403 })),
      http.get('*/v1/ops/whatsapp', () => new HttpResponse(null, { status: 403 })),
    );
    open('/ops');

    await screen.findByRole('button', { name: 'Iniciar' });
    expect(screen.queryByRole('button', { name: /Idioma/ })).toBeNull();
  });
});

describe('the first visit', () => {
  it('offers the language of the browser', async () => {
    browser('en-GB');
    open('/commands');

    await userEvent.click(await screen.findByRole('button', { name: 'Read it in English' }));

    await screen.findByRole('heading', { name: 'Every command of the bot' });
    expect(offer()).toBeNull();
  });

  it('offers Portuguese to who landed in English', async () => {
    browser('pt-PT');
    open('/en/commands');

    expect(await screen.findByRole('button', { name: 'Ver em português' })).toBeTruthy();
  });

  it('takes no for an answer', async () => {
    browser('en-US');
    open('/commands');

    await userEvent.click(await screen.findByRole('button', { name: 'No, thanks' }));

    expect(offer()).toBeNull();
    expect(localStorage.getItem('language')).toBe('pt');
    expect(window.location.pathname).toBe('/commands');
  });

  it('says nothing when the page is already in it', async () => {
    browser('en-US');
    open('/en/commands');

    await picker('EN, language: English');
    expect(offer()).toBeNull();
  });
});

describe('a command in English', () => {
  it('says its Portuguese name, which Discord and Telegram ask for', async () => {
    open('/en/commands/score');

    expect(await screen.findByText('/placar')).toBeTruthy();
    expect(screen.getByText('It also answers to ,placar.')).toBeTruthy();
  });
});

describe('the home in English', () => {
  it('has everything in it', async () => {
    open('/en');

    await screen.findByRole('heading', { name: 'Bring Resenhazord to the group chat' });
    const ranking = await screen.findByRole('region', { name: 'Most used this month' });
    expect(within(ranking).getByText(',score')).toBeTruthy();
    expect(within(ranking).getByText('1,234')).toBeTruthy();
    expect(within(ranking).getByRole('button', { name: 'Close' })).toBeTruthy();
    await waitFor(() => expect(document.title).toMatch(/a bot for WhatsApp/));
  });

  it('runs the commands by their English names', async () => {
    const sent: unknown[] = [];
    server.use(
      http.post('*/v1/public/chat/messages', async ({ request }) => {
        sent.push(await request.json());
        return HttpResponse.json({ kind: 'reply', parts: [{ text: 'Tabela', image: null }] });
      }),
    );
    open('/en');

    await userEvent.type(await screen.findByLabelText('Message'), ',ta{Enter}');
    await userEvent.type(screen.getByLabelText('League'), 'eng{Enter}{Enter}');

    await screen.findByText('Tabela');
    expect(sent).toEqual([expect.objectContaining({ text: ',table pl' })]);
  });

  it('answers an unknown address', async () => {
    open('/en/nothing');

    const link = await screen.findByRole('link', { name: 'Go to the home page' });
    expect(link.getAttribute('href')).toBe('/en');
  });
});
