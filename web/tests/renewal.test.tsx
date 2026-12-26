import { act, screen } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { http, HttpResponse } from 'msw';
import { RENEWAL_INTERVAL_MS } from '../src/useRenewal.js';
import { open } from './open.js';
import { server } from './server.js';

function panel(renewal: () => Response | Promise<Response>) {
  const session = { status: 200, role: 'admin' };
  const renewals = vi.fn(renewal);
  const reads = vi.fn();
  server.use(
    http.get('*/v1/me', () => {
      reads();
      return HttpResponse.json({ chat: 'discord:1', role: session.role }, session);
    }),
    http.post('*/v1/auth/renew', () => renewals()),
  );
  return { session, renewals, reads };
}

const renewed = () => new HttpResponse(null, { status: 204 });
const later = () => act(() => vi.advanceTimersByTimeAsync(RENEWAL_INTERVAL_MS));

describe('renewal', () => {
  beforeEach(() => {
    vi.useFakeTimers({ toFake: ['setInterval', 'clearInterval'] });
  });
  afterEach(() => {
    vi.useRealTimers();
  });

  it('renews on opening and then once per interval', async () => {
    const { renewals, reads } = panel(renewed);
    open('/painel');
    await vi.waitFor(() => expect(reads).toHaveBeenCalledTimes(2));
    expect(renewals).toHaveBeenCalledTimes(1);

    await later();

    await vi.waitFor(() => expect(reads).toHaveBeenCalledTimes(3));
    expect(renewals).toHaveBeenCalledTimes(2);
  });

  it('shows the role the person has now', async () => {
    const { session, reads } = panel(renewed);
    open('/painel');
    await vi.waitFor(() => expect(reads).toHaveBeenCalledTimes(2));
    session.role = 'member';

    await later();

    expect(await screen.findByText(/como membro/)).toBeTruthy();
  });

  it('goes to the login once the session is over', async () => {
    const { session } = panel(() => {
      session.status = 401;
      return new HttpResponse(null, { status: 401 });
    });

    open('/painel');

    expect(await screen.findByText(',login')).toBeTruthy();
  });

  it.each([
    ['answers 503', () => new HttpResponse(null, { status: 503 })],
    ['is out of reach', () => HttpResponse.error()],
  ])('keeps the page and tries again when the API %s', async (_, failure) => {
    const { renewals, reads } = panel(failure);
    open('/painel');
    await vi.waitFor(() => expect(renewals).toHaveBeenCalledTimes(1));

    await later();

    await vi.waitFor(() => expect(renewals).toHaveBeenCalledTimes(2));
    expect(screen.getByRole('heading', { name: 'Você entrou' })).toBeTruthy();
    expect(reads).toHaveBeenCalledTimes(1);
  });

  it('drops a renewal still in flight at the logout, and asks no more', async () => {
    panel(renewed);
    const inFlight: Request[] = [];
    server.use(
      http.post('*/v1/auth/renew', ({ request }) => {
        inFlight.push(request);
        return new Promise<Response>(() => {});
      }),
    );
    let answerLogout: (answer: Response) => void = () => {};
    const loggedOut = new Promise<Response>((resolve) => (answerLogout = resolve));
    server.use(http.post('*/v1/auth/logout', () => loggedOut));
    open('/painel');
    await vi.waitFor(() => expect(inFlight).toHaveLength(1));
    await userEvent.click(await screen.findByRole('button', { name: 'Sair' }));
    // Before the logout is even answered, or a late cookie could outlive it.
    await vi.waitFor(() => expect(inFlight[0]?.signal.aborted).toBe(true));
    answerLogout(new HttpResponse(null, { status: 204 }));
    await screen.findByText(',login');

    await later();

    expect(inFlight).toHaveLength(1);
  });
});
