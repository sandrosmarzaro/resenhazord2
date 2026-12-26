import { screen } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { http, HttpResponse, type JsonBodyType } from 'msw';
import { open } from './open.js';
import { server } from './server.js';

const AT = '2026-12-26T12:00:00Z';

function link(...states: JsonBodyType[]) {
  server.use(
    http.get('*/v1/ops/whatsapp', () =>
      HttpResponse.json(states.length > 1 ? states.shift() : states[0]),
    ),
  );
}

describe('whatsapp', () => {
  afterEach(() => {
    vi.useRealTimers();
  });

  it('offers nothing to press while it is connected', async () => {
    link({ status: 'open', since: AT, pairing_code: null });

    open('/ops/whatsapp');

    expect(await screen.findByText('O WhatsApp está conectado')).toBeTruthy();
    expect(screen.getByText(/^Desde 26\/12\/2026/)).toBeTruthy();
    expect(screen.queryByRole('button', { name: 'Conectar de novo' })).toBeNull();
  });

  it('pairs a lost session with the code that arrives', async () => {
    vi.useFakeTimers({ shouldAdvanceTime: true });
    const asked = vi.fn(() => new HttpResponse(null, { status: 202 }));
    server.use(http.post('*/v1/ops/whatsapp/repair', asked));
    link(
      { status: 'lost', since: AT, pairing_code: null },
      { status: 'pairing', since: AT, pairing_code: null },
      { status: 'pairing', since: AT, pairing_code: 'ABCD1234' },
      { status: 'open', since: AT, pairing_code: null },
    );
    open('/ops/whatsapp');

    await userEvent.click(await screen.findByRole('button', { name: 'Conectar de novo' }));

    expect(await screen.findByText('O código está chegando.')).toBeTruthy();
    expect(asked).toHaveBeenCalledOnce();
    await vi.advanceTimersByTimeAsync(3000);
    expect(await screen.findByText('ABCD-1234')).toBeTruthy();
    await vi.advanceTimersByTimeAsync(3000);
    expect(await screen.findByText('O WhatsApp está conectado')).toBeTruthy();
  });

  it('says when the request did not go through', async () => {
    server.use(
      http.post('*/v1/ops/whatsapp/repair', () => new HttpResponse(null, { status: 503 })),
    );
    link({ status: 'lost', since: AT, pairing_code: null });
    open('/ops/whatsapp');

    await userEvent.click(await screen.findByRole('button', { name: 'Conectar de novo' }));

    expect(await screen.findByText('Não deu certo. Tenta de novo.')).toBeTruthy();
  });

  it.each([
    [401, 'Só para o dono'],
    [404, 'O bot está sem WhatsApp'],
    [503, 'O painel não respondeu'],
  ])('answers %i with "%s"', async (status, words) => {
    server.use(
      http.get('*/v1/ops/whatsapp', () => new HttpResponse(null, { status })),
      http.get('*/v1/ops/platforms', () => new HttpResponse(null, { status: 401 })),
    );

    open('/ops/whatsapp');

    expect(await screen.findByText(words)).toBeTruthy();
  });

  it('knows nothing before the gateway speaks', async () => {
    link({ status: 'unknown', since: null, pairing_code: null });

    open('/ops/whatsapp');

    expect(await screen.findByText('O WhatsApp ainda não deu notícia')).toBeTruthy();
  });
});
