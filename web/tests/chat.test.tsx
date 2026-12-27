import { screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { http, HttpResponse } from 'msw';
import { open } from './open.js';
import { server } from './server.js';

const reply = (...parts: { text: string; image?: string }[]) =>
  HttpResponse.json({
    kind: 'reply',
    parts: parts.map(({ text, image }) => ({ text, image: image ?? null })),
  });
const kind = (name: string) => HttpResponse.json({ kind: name, parts: [] });
// The machine's, as the browser says it.
const { timeZone: timezone } = new Intl.DateTimeFormat().resolvedOptions();
const status = (code: number, headers = {}) => new HttpResponse(null, { status: code, headers });

/** Opens the home with the chat, which answers these, one for each message. */
const visit = async (...answers: (() => Response)[]) => {
  const sent: unknown[] = [];
  server.use(
    http.get('*/v1/public/chat', () => HttpResponse.json({ site_key: 'site' })),
    http.post('*/v1/public/chat/messages', async ({ request }) => {
      sent.push(await request.json());
      return answers[sent.length - 1]?.();
    }),
  );
  open('/');
  await screen.findByRole('region', { name: 'Fala com o Resenhazord' });
  return sent;
};
const log = () => screen.getByRole('log', { name: 'Conversa' });
const type = (text: string) => userEvent.type(screen.getByLabelText('Mensagem'), `${text}{Enter}`);

const turnstile = (token?: string) => {
  const render = vi.fn((_box: HTMLElement, options: Record<string, unknown>) => {
    const answer = options[token ? 'callback' : 'error-callback'] as (token?: string) => void;
    queueMicrotask(() => answer(token));
    return 'widget';
  });
  const remove = vi.fn();
  return { render, remove };
};

beforeEach(() => {
  // As in Chrome.
  Element.prototype.scrollTo = vi.fn(() => Promise.resolve());
});
afterEach(() => {
  delete window.turnstile;
  document.head.querySelectorAll('script').forEach((script) => script.remove());
});

describe('the chat', () => {
  it.each([
    ['it is closed', () => status(404)],
    ['the API is down', () => HttpResponse.error()],
  ])('is not on the home while %s', async (_case, answer) => {
    const asked = vi.fn(answer);
    server.use(http.get('*/v1/public/chat', asked));
    open('/');

    await screen.findByRole('region', { name: 'Resenhazord' });
    await waitFor(() => expect(asked).toHaveBeenCalled());
    expect(screen.queryByRole('log')).toBeNull();
  });

  it('runs what is typed', async () => {
    const sent = await visit(() => reply({ text: '*Coala*\n\n> Dorme _muito_.', image: 'cG5n' }));

    await type('  ,animal ');

    await within(log()).findByText('Coala');
    expect(sent).toEqual([{ text: ',animal', timezone }]);
    expect(log().textContent).toContain(',animalCoala\n\nDorme muito.');
    expect(log().querySelector('img')?.src).toBe('data:image;base64,cG5n');
    expect(screen.getByLabelText<HTMLInputElement>('Mensagem').value).toBe('');
  });

  it('shows a mark inside another', async () => {
    await visit(() => reply({ text: '_(use *show* no grupo)_' }));

    await type(',menu');

    const word = await within(log()).findByText('show');
    expect(word.tagName).toBe('STRONG');
    expect(word.parentElement?.tagName).toBe('EM');
  });

  it('runs a suggestion', async () => {
    const sent = await visit(() => reply({ text: 'Dólar' }));

    await userEvent.click(screen.getByRole('button', { name: ',moeda' }));

    await within(log()).findByText('Dólar');
    expect(sent).toEqual([{ text: ',moeda', timezone }]);
  });

  it('sends nothing when nothing was typed', async () => {
    const sent = await visit();

    await type('   ');

    expect(sent).toEqual([]);
  });

  it('waits for an answer before the next command', async () => {
    let answer = () => {};
    const waiting = new Promise<void>((resolve) => (answer = resolve));
    const sent: unknown[] = [];
    await visit();
    server.use(
      http.post('*/v1/public/chat/messages', async ({ request }) => {
        sent.push(await request.json());
        await waiting;
        return reply({ text: '17' });
      }),
    );

    await type(',d20');
    expect(screen.getByText('digitando…')).toBeTruthy();
    await type(',lua');
    answer();

    await within(log()).findByText('17');
    expect(sent).toEqual([{ text: ',d20', timezone }]);
  });

  it.each([
    ['a command of the groups', () => kind('group_only'), 'Esse só funciona no grupo', 3],
    ['what it does not know', () => kind('unknown'), 'Esse eu não conheço', 0],
    ['too many in a row', () => status(429, { 'Retry-After': '600' }), 'em uns dez minutos', 3],
    ['too many in a day', () => status(429, { 'Retry-After': '86400' }), 'Volta amanhã', 3],
    ['a chat that closed', () => status(404), 'O chat fechou', 3],
    ['a busy bot', () => status(503), 'Tô ocupado agora', 0],
    ['no network', () => HttpResponse.error(), 'Tô ocupado agora', 0],
  ])('answers %s', async (_case, answer, said, links) => {
    await visit(answer);

    await type(',stic');

    await within(log()).findByText(new RegExp(said));
    expect(within(log()).queryAllByRole('link')).toHaveLength(links);
  });
});

describe('the check', () => {
  const session = (code: number) => {
    const tokens: unknown[] = [];
    server.use(
      http.post('*/v1/public/chat/session', async ({ request }) => {
        tokens.push(await request.json());
        return status(code);
      }),
    );
    return tokens;
  };

  it('opens the chat and sends the message again', async () => {
    const sent = await visit(
      () => status(401),
      () => reply({ text: '17' }),
    );
    const tokens = session(204);
    window.turnstile = turnstile('token');

    await type(',d20');

    await within(log()).findByText('17');
    expect(tokens).toEqual([{ token: 'token' }]);
    expect(sent).toEqual([
      { text: ',d20', timezone },
      { text: ',d20', timezone },
    ]);
    expect(window.turnstile.remove).toHaveBeenCalledWith('widget');
  });

  it('says when it was not passed', async () => {
    await visit(() => status(401));
    session(401);
    window.turnstile = turnstile('token');

    await type(',d20');

    expect(await within(log()).findByText(/não é um robô/)).toBeTruthy();
  });

  it('gives up when the check breaks', async () => {
    await visit(() => status(401));
    window.turnstile = turnstile();

    await type(',d20');

    expect(await within(log()).findByText(/Tô ocupado/)).toBeTruthy();
    expect(window.turnstile.remove).toHaveBeenCalledWith('widget');
  });

  const script = () =>
    waitFor(() => {
      const found = document.head.querySelector('script');
      expect(found?.src).toContain('https://challenges.cloudflare.com/');
      return found;
    });

  it('loads it only when it is needed', async () => {
    await visit(
      () => status(401),
      () => reply({ text: '17' }),
    );
    session(204);
    expect(document.head.querySelector('script')).toBeNull();

    await type(',d20');
    const found = await script();
    window.turnstile = turnstile('token');
    found?.dispatchEvent(new Event('load'));

    expect(await within(log()).findByText('17')).toBeTruthy();
  });

  it.each(['load', 'error'])('gives up when the script ends in %s without it', async (event) => {
    await visit(() => status(401));

    await type(',d20');
    (await script())?.dispatchEvent(new Event(event));

    expect(await within(log()).findByText(/Tô ocupado/)).toBeTruthy();
  });
});
