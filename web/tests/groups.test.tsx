import { screen } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { http, HttpResponse } from 'msw';
import { open } from './open.js';
import { server } from './server.js';

const GROUPS = [
  { chat: 'whatsapp:1@g.us', name: 'Resenha', role: 'admin' },
  { chat: 'whatsapp:2@g.us', name: '', role: 'member' },
];

const listAnswers = (groups: typeof GROUPS) =>
  server.use(http.get('*/v1/groups', () => HttpResponse.json(groups)));

function choiceAnswers(status: number) {
  const choices: unknown[] = [];
  server.use(
    http.post('*/v1/auth/group', async ({ request }) => {
      choices.push(await request.json());
      return new HttpResponse(null, { status });
    }),
  );
  return choices;
}

describe('groups', () => {
  it.each(['/panel', '/panel/stats', '/panel/suggest'])(
    'sends who has no group yet from %s to choose one',
    async (address) => {
      const noGroup = () => new HttpResponse(null, { status: 409 });
      server.use(
        http.get('*/v1/me', noGroup),
        http.get('*/v1/config', noGroup),
        http.get('*/v1/stats', noGroup),
        http.get('*/v1/commands', noGroup),
      );
      listAnswers(GROUPS);

      open(address);

      expect(await screen.findByRole('heading', { name: 'Qual grupo?' })).toBeTruthy();
      expect(screen.getAllByRole('listitem').map((item) => item.textContent)).toEqual([
        'ResenhaVocê é adminAbrir',
        'Grupo do WhatsAppVocê é membroAbrir',
      ]);
    },
  );

  it.each(['Configurações', 'Mais usados', 'Ensinar o bot'])(
    'stops who opens %s before choosing a group',
    async (section) => {
      listAnswers(GROUPS);
      server.use(http.get('*/v1/me', () => new HttpResponse(null, { status: 409 })));
      open('/panel/groups');

      await userEvent.click(await screen.findByRole('link', { name: section }));

      const warning = screen.getByRole('alertdialog', { name: 'Painel do grupo' });
      expect(warning.textContent).toContain('Escolhe um grupo da lista primeiro.');
      expect(window.location.pathname).toBe('/panel/groups');

      const accept = screen.getByRole('button', { name: 'OK' });
      expect(document.activeElement).toBe(accept);

      await userEvent.click(accept);
      expect(screen.queryByRole('alertdialog')).toBeNull();
      expect(screen.getByRole('button', { name: 'Abrir Resenha' })).toBeTruthy();
    },
  );

  it.each([
    ['has a group', () => HttpResponse.json(GROUPS[0])],
    ['may have one', () => HttpResponse.error()],
  ])('lets who %s walk around', async (_case, me) => {
    listAnswers(GROUPS);
    server.use(
      http.get('*/v1/me', me),
      http.get('*/v1/stats', () => HttpResponse.json([])),
    );
    open('/panel/groups');

    await userEvent.click(await screen.findByRole('link', { name: 'Mais usados' }));

    expect(await screen.findByRole('heading', { name: 'O que o grupo mais usa' })).toBeTruthy();
  });

  it('opens the panel of the group that was chosen', async () => {
    listAnswers(GROUPS);
    const choices = choiceAnswers(204);
    server.use(http.get('*/v1/me', () => HttpResponse.json(GROUPS[0])));
    open('/panel/groups');

    await userEvent.click(await screen.findByRole('button', { name: 'Abrir Resenha' }));

    expect(await screen.findByRole('heading', { name: 'Resenha' })).toBeTruthy();
    expect(choices).toEqual([{ chat: 'whatsapp:1@g.us' }]);
  });

  it.each([
    [404, 'Você não está mais nesse grupo.'],
    [503, 'Não deu certo. Tenta de novo.'],
  ])('explains a choice refused with %i', async (status, words) => {
    listAnswers(GROUPS);
    choiceAnswers(status);
    open('/panel/groups');

    await userEvent.click(await screen.findByRole('button', { name: 'Abrir Resenha' }));

    expect((await screen.findByText(words)).getAttribute('role')).toBe('alert');
  });

  it('asks for a new login when the session ends before the choice', async () => {
    listAnswers(GROUPS);
    choiceAnswers(401);
    open('/panel/groups');

    await userEvent.click(await screen.findByRole('button', { name: 'Abrir Resenha' }));

    expect(await screen.findByText(',login')).toBeTruthy();
  });

  it('says when there is no group', async () => {
    listAnswers([]);

    open('/panel/groups');

    expect(await screen.findByText('Não achei nenhum grupo com você e o bot.')).toBeTruthy();
  });

  it.each([
    [401, 'O painel dos seus grupos'],
    [503, 'O painel não respondeu'],
  ])('answers a list that got %i with "%s"', async (status, heading) => {
    server.use(http.get('*/v1/groups', () => new HttpResponse(null, { status })));

    open('/panel/groups');

    expect(await screen.findByRole('heading', { name: heading })).toBeTruthy();
  });
});
