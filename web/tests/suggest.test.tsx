import { screen } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { http, HttpResponse } from 'msw';
import { open } from './open.js';
import { server } from './server.js';

function form(status = 204) {
  const sent: unknown[] = [];
  server.use(
    http.get('*/v1/commands', () => HttpResponse.json(['d20', 'música'])),
    http.post('*/v1/suggestions', async ({ request }) => {
      sent.push(await request.json());
      return new HttpResponse(null, { status });
    }),
  );
  open('/panel/suggest');
  return sent;
}

const request = () => screen.findByLabelText<HTMLInputElement>('Quando alguém pedir');
const command = () => screen.findByLabelText<HTMLInputElement>('O bot roda');

async function send() {
  await userEvent.type(await request(), 'toca um rock');
  await userEvent.type(await command(), ',música rock');
  await userEvent.click(screen.getByRole('button', { name: 'Mandar' }));
}

describe('suggest', () => {
  it('sends the request and its command, and clears the form', async () => {
    const sent = form();

    await send();

    expect(await screen.findByText('Valeu! Se o dono aprovar, o bot aprende.')).toBeTruthy();
    expect(sent).toEqual([{ text: 'toca um rock', command: ',música rock' }]);
    expect([(await request()).value, (await command()).value]).toEqual(['', '']);
  });

  it('takes no edit while it sends, so the clearing loses nothing', async () => {
    form();
    let resolve = () => {};
    const promise = new Promise<void>((done) => (resolve = done));
    server.use(
      http.post('*/v1/suggestions', async () => {
        await promise;
        return new HttpResponse(null, { status: 204 });
      }),
    );

    await send();

    expect([(await request()).disabled, (await command()).disabled]).toEqual([true, true]);
    resolve();
    expect(await screen.findByText(/^Valeu!/)).toBeTruthy();
  });

  it('completes with the commands of the chat', async () => {
    form();

    const options = (await command()).list!.options;

    expect([...options].map(({ value }) => value)).toEqual([',d20', ',música']);
  });

  it.each([
    [422, 'Esse comando não existe. Escolhe um da lista.'],
    [429, 'Você já mandou 20 hoje. Volta amanhã.'],
    [503, 'Não deu certo. Tenta de novo.'],
  ])('keeps what was typed and explains a %i', async (status, words) => {
    form(status);

    await send();

    expect(await screen.findByText(words)).toBeTruthy();
    expect((await request()).value).toBe('toca um rock');
  });

  it.each([
    [401, 'O painel dos seus grupos'],
    [503, 'O painel não respondeu'],
  ])('answers %i with "%s"', async (status, words) => {
    server.use(http.get('*/v1/commands', () => new HttpResponse(null, { status })));

    open('/panel/suggest');

    expect(await screen.findByText(words)).toBeTruthy();
  });
});
