import { screen, waitFor } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import html from '../index.html?raw';
import { pages, renderBody, renderHead, renderSitemap, texts } from '../src/prerender.js';
import { HOME_TITLE } from '../src/useTitle.js';
import { open } from './open.js';

describe('the home without JavaScript', () => {
  it('says what the bot is and leads to it', async () => {
    document.body.innerHTML = await renderBody('/');
    onTestFinished(() => void (document.body.innerHTML = ''));

    expect(screen.getByRole('heading', { level: 1 }).textContent).toBe(
      'Bota o Resenhazord na resenha',
    );
    const address = (name: string) => screen.getByRole('link', { name }).getAttribute('href');
    expect(address('Abrir no Telegram')).toBe('https://t.me/resenhazord_bot');
    expect(address('Entrar no painel')).toBe('/panel');
  });

  it('has no inline style, which the policy refuses', async () => {
    expect(await renderBody('/')).not.toContain('style=');
  });

  it('does not tell the time of the build', async () => {
    expect(await renderBody('/')).toContain('<time class="clock">--:--</time>');
  });
});

describe('the title of the tab', () => {
  it('is the same in the HTML and in the browser', () => {
    expect(html).toContain(`<title>${HOME_TITLE}</title>`);
  });

  it('follows the screen', async () => {
    open('/');
    await waitFor(() => expect(document.title).toBe(HOME_TITLE));

    await userEvent.click(await screen.findByRole('link', { name: 'Entrar no painel' }));

    await waitFor(() => expect(document.title).not.toBe(HOME_TITLE));
    expect(document.title).toMatch(/ \| Resenhazord$/);
  });
});

describe('the pages of the commands', () => {
  it('say everything without JavaScript', async () => {
    document.body.innerHTML = await renderBody('/commands/figurinha');
    onTestFinished(() => void (document.body.innerHTML = ''));

    expect(screen.getByRole('heading', { level: 1 }).textContent).toBe(
      'Fazer figurinha com foto, GIF ou vídeo',
    );
    expect(screen.getByText(',figurinha circle')).toBeTruthy();
  });

  it('are found by their own title and address', () => {
    const page = pages.find(({ path }) => path === '/commands/figurinha')!;

    const head = renderHead(page);

    expect(head).toContain('<title>Fazer figurinha com foto, GIF ou vídeo | Resenhazord</title>');
    expect(head).toContain('href="https://resenhazord.smarzaro.dev/commands/figurinha"');
    expect(head).toContain('"position":3');
    expect(renderHead(pages[0]!)).not.toContain('"position":3');
  });

  it('are all in the sitemap, with the home', () => {
    const addresses = renderSitemap().match(/<loc>/g);

    expect(addresses).toHaveLength(pages.length + 1);
  });
});

describe('the texts for assistants', () => {
  const written = Object.fromEntries(texts);

  it('say what the bot is and lead to each command', () => {
    const site = written['llms.txt'];

    expect(site).toContain('# Resenhazord\n\n> Bot grátis');
    expect(site).toContain(
      '- [,placar](https://resenhazord.smarzaro.dev/commands/placar.md): Placar ao vivo',
    );
    expect(texts).toHaveLength(pages.length);
  });

  it('say how to ask for a command and where it works', () => {
    const ban = written['commands/ban.md'];

    expect(ban).toContain('- `,ban @fulano`: A pessoa marcada sai do grupo');
    expect(ban).toContain('- Só funciona em grupo');
    expect(ban).not.toContain('Discord');
    expect(ban).not.toContain('Outros nomes');
    expect(written['commands/placar.md']).toContain('- Outros nomes: `,score`');
  });
});
