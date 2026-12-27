import { fireEvent, screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { http, HttpResponse } from 'msw';
import { open } from './open.js';
import { server } from './server.js';

const reply = (...parts: { text: string; image?: string; audio?: string }[]) =>
  HttpResponse.json({
    kind: 'reply',
    parts: parts.map(({ text, image = null, audio = null }) => ({ text, image, audio })),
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

  it('plays an audio, one at a time', async () => {
    const play = vi.spyOn(HTMLMediaElement.prototype, 'play').mockResolvedValue();
    const pause = vi.spyOn(HTMLMediaElement.prototype, 'pause').mockReturnValue();
    onTestFinished(() => {
      play.mockRestore();
      pause.mockRestore();
    });
    await visit(() => reply({ text: '', audio: 'bXAz' }, { text: '', audio: 'bXAz' }));
    await type(',lua');
    const [button] = await within(log()).findAllByRole('button', { name: 'Tocar' });
    const [first, second] = log().querySelectorAll('audio');
    expect(first!.src).toBe('data:audio/mpeg;base64,bXAz');

    await userEvent.click(button!);

    expect(play.mock.instances).toEqual([first]);
    fireEvent.play(first!);
    expect(pause.mock.instances).toEqual([second]);

    await userEvent.click(within(log()).getByRole('button', { name: 'Pausar' }));

    expect(pause.mock.instances).toEqual([second, first]);
    fireEvent.pause(first!);
    expect(within(log()).queryByRole('button', { name: 'Pausar' })).toBeNull();
  });

  it('survives an audio that is stopped before it starts', async () => {
    const play = vi
      .spyOn(HTMLMediaElement.prototype, 'play')
      .mockRejectedValue(new DOMException('Interrupted', 'AbortError'));
    onTestFinished(() => play.mockRestore());
    await visit(() => reply({ text: '', audio: 'bXAz' }));
    await type(',lua');

    await userEvent.click(await within(log()).findByRole('button', { name: 'Tocar' }));

    expect(within(log()).getByRole('button', { name: 'Tocar' })).toBeTruthy();
  });

  it('takes a sentence to say, and the language to say it in', async () => {
    const sent = await visit(() => reply({ text: 'ok' }));
    await userEvent.type(screen.getByLabelText('Mensagem'), ',áudio{ArrowDown}{Enter}');
    const sentence = 'Bom dia, pessoal, hoje o churrasco é na minha casa';

    await userEvent.type(await screen.findByLabelText('Texto'), sentence);
    await userEvent.type(screen.getByLabelText('Língua'), 'Espanhol{Enter}{Enter}');

    await within(log()).findByText('ok');
    expect(sent).toEqual([{ text: `,áudio ${sentence} es-es`, timezone }]);
  });

  it('shows where the audio is, and goes elsewhere in it', async () => {
    await visit(() => reply({ text: '', audio: 'bXAz' }));
    await type(',lua');
    const place = await within(log()).findByRole('slider', { name: 'Posição do áudio' });
    const audio = log().querySelector('audio')!;
    Object.defineProperty(audio, 'duration', { value: 75 });
    fireEvent.durationChange(audio);
    audio.currentTime = 9;

    fireEvent.timeUpdate(audio);

    expect(log().textContent).toContain('0:09 / 1:15');
    fireEvent.change(place, { target: { value: '61' } });
    expect(audio.currentTime).toBe(61);
    expect(place.getAttribute('aria-valuetext')).toBe('1:01');
  });

  it('shows a mark inside another', async () => {
    await visit(() => reply({ text: '_(use *show* no grupo)_' }));

    await type(',lua');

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

  it('puts the suggestions away once the talk starts', async () => {
    await visit(() => reply({ text: '17' }));

    await type(',d20');

    await within(log()).findByText('17');
    expect(screen.queryByRole('button', { name: ',moeda' })).toBeNull();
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

    await type(',figurinha circle');

    await within(log()).findByText(new RegExp(said));
    expect(within(log()).queryAllByRole('link')).toHaveLength(links);
  });
});

const message = () => screen.getByLabelText<HTMLInputElement>('Mensagem');
const choices = () => screen.queryAllByRole('option').map(({ textContent }) => textContent);
const chosen = () => screen.queryByRole('option', { selected: true })?.textContent;

describe('writing a command', () => {
  it('suggests by name, then by subject', async () => {
    await visit();

    await userEvent.type(message(), ',po');

    const found = choices();
    expect(found[0]).toMatch(/^,pokémon/);
    expect(found).toContain(',horóscopoHoróscopo do dia por signo');
  });

  it('puts what is only for groups at the end', async () => {
    await visit();

    await userEvent.type(message(), ',fi');

    expect(choices()[0]).toMatch(/^,filme/);
    expect(choices().at(-1)).toMatch(/só no grupo$/);
  });

  it('fills in the options with the keyboard', async () => {
    const sent = await visit(() => reply({ text: 'Tabela' }));

    await userEvent.type(message(), ',ta{Enter}');
    expect(document.activeElement).toBe(screen.getByLabelText('Liga'));
    await userEvent.keyboard('{ArrowDown}{ArrowDown}{ArrowUp}{ArrowUp}{ArrowDown}{ArrowDown}{Tab}');
    expect(document.activeElement).toBe(screen.getByLabelText('Zona'));
    await userEvent.keyboard('rebai{Enter}{Enter}');

    await within(log()).findByText('Tabela');
    expect(sent).toEqual([{ text: ',tabela pl z4', timezone }]);
    expect(document.activeElement).toBe(message());
  });

  it('fills in the options with the mouse', async () => {
    const sent = await visit(() => reply({ text: 'Tabela' }));

    await userEvent.type(message(), ',ta');
    await userEvent.click(screen.getByRole('option', { name: /,tabela/ }));
    await userEvent.click(screen.getByRole('option', { name: 'Inglês' }));
    await userEvent.click(screen.getByLabelText('Liga'));
    expect(choices()).toHaveLength(9);
    await userEvent.click(screen.getByRole('button', { name: 'Enviar' }));

    await within(log()).findByText('Tabela');
    expect(sent).toEqual([{ text: ',tabela pl', timezone }]);
  });

  it('takes what is typed and is not on the list', async () => {
    const sent = await visit(() => reply({ text: 'Cotação' }));

    await userEvent.type(message(), ',moeda{Enter}');
    await userEvent.type(screen.getByLabelText('Valor'), '50');
    await userEvent.type(screen.getByLabelText('Moeda'), 'prata{Enter}');

    await within(log()).findByText('Cotação');
    expect(sent).toEqual([{ text: ',moeda 50 prata', timezone }]);
  });

  it('adds the word the bot expects before a number', async () => {
    const sent = await visit(() => reply({ text: 'Filme' }));

    await userEvent.type(message(), ',filme{Enter}100{Enter}');

    await within(log()).findByText('Filme');
    expect(sent).toEqual([{ text: ',filme top 100', timezone }]);
  });

  it('asks for what the command needs', async () => {
    const sent = await visit();

    await userEvent.type(message(), ',horoscopo{Enter}{Enter}');

    expect(sent).toEqual([]);
    expect(screen.getByLabelText<HTMLInputElement>('Signo').validity.valueMissing).toBe(true);
  });

  it('does not take spaces for what the command needs', async () => {
    const sent = await visit();

    await userEvent.type(message(), ',horoscopo{Enter}');
    await userEvent.keyboard('  ');
    await userEvent.click(screen.getByRole('button', { name: 'Enviar' }));

    expect(sent).toEqual([]);
  });

  it('keeps what was typed in full', async () => {
    const sent = await visit(() => reply({ text: 'Verso' }));

    await userEvent.type(message(), ',alc{Enter}');
    await userEvent.type(screen.getByLabelText('Língua'), 'Português{Enter}{Enter}');

    await within(log()).findByText('Verso');
    expect(sent).toEqual([{ text: ',alcorão pt', timezone }]);
  });

  it('leaves the keys to who is composing a character', async () => {
    await visit();

    await userEvent.type(message(), ',ta');
    fireEvent.keyDown(message(), { key: 'Enter', isComposing: true });

    expect(message().value).toBe(',ta');
  });

  it('gives up on the command', async () => {
    await visit();
    const again = () => userEvent.type(message(), ',ta{Enter}');

    await again();
    await userEvent.keyboard('{Backspace}');
    expect(document.activeElement).toBe(message());

    await again();
    await userEvent.keyboard('{Escape}');
    expect(choices()).toEqual([]);
    await userEvent.keyboard('{Escape}');
    expect(document.activeElement).toBe(message());

    await again();
    await userEvent.click(screen.getByRole('button', { name: 'Trocar de comando' }));
    expect(document.activeElement).toBe(message());
  });

  it('suggests again with the arrow', async () => {
    await visit();

    await userEvent.type(message(), ',ta{Escape}');
    expect(choices()).toEqual([]);
    await userEvent.keyboard('{ArrowDown}');

    expect(chosen()).toMatch(/^,tabela/);
  });

  it('goes back to the box before', async () => {
    await visit();

    await userEvent.type(message(), ',ta{Enter}');
    await userEvent.type(screen.getByLabelText('Zona'), 'x{Backspace}{Backspace}');

    expect(document.activeElement).toBe(screen.getByLabelText('Liga'));
  });

  it('selects nothing until something is typed', async () => {
    await visit();

    await userEvent.type(message(), ',ta{Backspace}');
    expect(chosen()).toMatch(/^,/);
    await userEvent.type(message(), '{Backspace}{Backspace}');

    expect(choices()).toEqual([]);
  });

  it('waits for the answer before another', async () => {
    let answer = () => {};
    const waiting = new Promise<void>((resolve) => (answer = resolve));
    await visit();
    const asked = vi.fn();
    server.use(
      http.post('*/v1/public/chat/messages', async () => {
        asked();
        await waiting;
        return reply({ text: '17' });
      }),
    );
    await userEvent.type(message(), ',ta{Enter}');
    await userEvent.click(screen.getByRole('button', { name: ',animal' }));

    await userEvent.click(screen.getByLabelText('Liga'));
    await userEvent.keyboard('{Enter}');
    expect(screen.getByLabelText('Liga')).toBeTruthy();
    await userEvent.click(screen.getByRole('button', { name: 'Todos os comandos' }));
    await userEvent.click(screen.getByRole('button', { name: /^,lua/ }));
    answer();

    await within(log()).findByText('17');
    expect(asked).toHaveBeenCalledTimes(1);
  });
});

describe('the list of commands', () => {
  const list = () => screen.queryByRole('region', { name: 'Todos os comandos' });
  const burger = () => screen.getByRole('button', { name: 'Todos os comandos' });
  const search = async (text: string) => {
    await userEvent.click(burger());
    await userEvent.type(screen.getByLabelText('Buscar comando'), text);
    return within(list()!);
  };

  it('finds a command and runs it', async () => {
    const sent = await visit(() => reply({ text: 'Coala' }));

    const found = await search('curiosidade');
    await userEvent.click(found.getByRole('button', { name: /,animal/ }));

    await within(log()).findByText('Coala');
    expect(sent).toEqual([{ text: ',animal', timezone }]);
    expect(list()).toBeNull();
  });

  it('opens the options of the one that has them', async () => {
    const sent = await visit();

    const found = await search('table');
    await userEvent.click(found.getByRole('button', { name: /,tabela/ }));

    expect(document.activeElement).toBe(screen.getByLabelText('Liga'));
    expect(sent).toEqual([]);
  });

  it('says what only works in a group', async () => {
    const sent = await visit();

    const found = await search('figurinha com foto');
    await userEvent.click(found.getByRole('button', { name: /só no grupo/ }));

    await within(log()).findByText(/Esse só funciona no grupo/);
    expect(sent).toEqual([]);
  });

  it('says when nothing was found', async () => {
    await visit();

    const found = await search('xyz');

    expect(found.getByText('Nenhum comando com isso.')).toBeTruthy();
    expect(found.queryByRole('heading')).toBeNull();
  });

  it('closes, and gives the keyboard back', async () => {
    await visit();

    await search('a{Escape}');
    expect(list()).toBeNull();
    expect(document.activeElement).toBe(burger());

    const { getByRole } = await search('a');
    await userEvent.click(getByRole('button', { name: 'Fechar' }));
    expect(list()).toBeNull();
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
