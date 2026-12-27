import { screen, waitFor } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import shell from '../index.html?raw';
import {
  pages,
  renderBody,
  renderHead,
  renderPage,
  renderSitemap,
  texts,
} from '../src/prerender.js';
import { about, SITE } from '../src/site.js';
import { open } from './open.js';

const { title: HOME_TITLE } = about.pt;
const at = (address: string) => pages.find(({ path }) => path === address)!;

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
    expect(renderHead(at('/'))).toContain(`<title>${HOME_TITLE}</title>`);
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
    const head = renderHead(at('/commands/figurinha'));

    expect(head).toContain('<title>Fazer figurinha com foto, GIF ou vídeo | Resenhazord</title>');
    expect(head).toContain('href="https://resenhazord.smarzaro.dev/commands/figurinha"');
    expect(head).toContain('"position":3');
    expect(renderHead(at('/commands'))).not.toContain('"position":3');
  });

  it('are all in the sitemap', () => {
    const addresses = renderSitemap().match(/<loc>/g);

    expect(addresses).toHaveLength(pages.length);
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
    // One for each command, and one for the site, in each language.
    expect(texts).toHaveLength(pages.length - 2);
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

describe('the pages in English', () => {
  it('are whole, from the language of the page to its text', async () => {
    const html = await renderPage(shell, at('/en/commands/sticker'));

    expect(html).toContain('<html lang="en-US">');
    expect(html).toContain(
      '<title>Make stickers from photos, GIFs and videos | Resenhazord</title>',
    );
    expect(html).toContain('<h1>Make stickers from photos, GIFs and videos</h1>');
    expect(html).toContain('Bring the bot to your group');
  });

  it('tell search engines that the bot itself speaks Portuguese', () => {
    const head = renderHead(at('/en'));

    expect(head).toContain('"inLanguage":"pt-BR"');
    expect(head).toContain('"priceCurrency":"USD"');
  });

  it.each([
    ['/', '/', '/en'],
    ['/en/commands', '/commands', '/en/commands'],
    ['/commands/figurinha', '/commands/figurinha', '/en/commands/sticker'],
    ['/en/commands/score', '/commands/placar', '/en/commands/score'],
  ])('and %s say where the other is', (address, portuguese, english) => {
    const head = renderHead(at(address));

    expect(head).toContain(`hrefLang="pt-BR" href="${SITE}${portuguese}"`);
    expect(head).toContain(`hrefLang="en-US" href="${SITE}${english}"`);
    expect(head).toContain(`hrefLang="x-default" href="${SITE}${english}"`);
  });
});
