import { screen, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { commands } from '../src/commands/catalog.js';
import listed from '../src/commands/commands.json';
import { open } from './open.js';

describe('the commands', () => {
  it('have each a page of their own', () => {
    expect(commands).toHaveLength(listed.length);
    expect(new Set(commands.map(({ slug }) => slug)).size).toBe(listed.length);
    for (const { slug } of commands) expect(slug).toMatch(/^[a-z0-9]+$/);
  });

  it('are listed, and lead to their page', async () => {
    open('/commands');

    await userEvent.click(await screen.findByRole('link', { name: ',placar' }));

    expect(
      await screen.findByRole('heading', { name: 'Placar ao vivo dos jogos de futebol' }),
    ).toBeTruthy();
    expect(screen.getByText('Também atende por ,score.')).toBeTruthy();
    expect(screen.getByRole('link', { name: 'Testar no site' })).toBeTruthy();
    expect(document.title).toBe('Placar ao vivo dos jogos de futebol | Resenhazord');
  });

  it('say when they only work in a WhatsApp group', async () => {
    open('/commands/ban');

    expect(await screen.findByText('Só funciona em grupo.')).toBeTruthy();
    const main = within(screen.getByRole('main'));
    expect(main.getByRole('link', { name: 'Chamar no WhatsApp' })).toBeTruthy();
    expect(main.queryByRole('link', { name: 'Adicionar ao Discord' })).toBeNull();
  });

  it('that do not exist have no page', async () => {
    open('/commands/nada');

    expect(await screen.findByText('Não tem nada aqui')).toBeTruthy();
  });
});
