import { screen, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { commands } from '../src/commands/catalog.js';
import listed from '../src/commands/commands.json';
import { languages } from '../src/language.js';
import { open } from './open.js';

describe('the commands', () => {
  it.each(languages)('have each a page of their own in %s', (language) => {
    const slugs = commands[language].map(({ slug }) => slug);

    expect(slugs).toHaveLength(listed.length);
    expect(new Set(slugs).size).toBe(listed.length);
    for (const slug of slugs) expect(slug).toMatch(/^[a-z0-9]+$/);
  });

  it.each(languages)('are shown in %s by a name the bot knows', (language) => {
    for (const { key, name } of commands[language]) {
      const { aliases } = listed.find((command) => command.name === key)!;
      expect([key, ...aliases]).toContain(name);
    }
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

describe('going to another page', () => {
  it('starts at the top, with the keyboard in it', async () => {
    const scrollTo = vi.spyOn(window, 'scrollTo');
    onTestFinished(() => scrollTo.mockRestore());
    open('/commands');
    const link = await screen.findByRole('link', { name: ',placar' });
    expect(scrollTo).not.toHaveBeenCalled();

    await userEvent.click(link);

    await screen.findByRole('heading', { name: 'Placar ao vivo dos jogos de futebol' });
    expect(scrollTo).toHaveBeenCalledWith(0, 0);
    expect(document.activeElement).toBe(screen.getByRole('main'));
  });

  it('leaves the scroll to the browser when coming back', async () => {
    open('/commands');
    await userEvent.click(await screen.findByRole('link', { name: ',placar' }));
    await screen.findByRole('heading', { name: 'Placar ao vivo dos jogos de futebol' });
    const scrollTo = vi.spyOn(window, 'scrollTo');
    onTestFinished(() => scrollTo.mockRestore());

    window.history.back();

    await screen.findByRole('heading', { name: 'Todos os comandos do bot' });
    expect(document.activeElement).toBe(screen.getByRole('main'));
    expect(scrollTo).not.toHaveBeenCalled();
  });
});
