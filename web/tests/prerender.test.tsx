import { screen, waitFor } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import html from '../index.html?raw';
import { renderHome } from '../src/prerender.js';
import { HOME_TITLE } from '../src/useTitle.js';
import { open } from './open.js';

describe('the home without JavaScript', () => {
  it('says what the bot is and leads to it', async () => {
    document.body.innerHTML = await renderHome();
    onTestFinished(() => void (document.body.innerHTML = ''));

    expect(screen.getByRole('heading', { level: 1 }).textContent).toBe(
      'Bota o Resenhazord na resenha',
    );
    const address = (name: string) => screen.getByRole('link', { name }).getAttribute('href');
    expect(address('Abrir no Telegram')).toBe('https://t.me/resenhazord_bot');
    expect(address('Entrar no painel')).toBe('/panel');
  });

  it('has no inline style, which the policy refuses', async () => {
    expect(await renderHome()).not.toContain('style=');
  });

  it('does not tell the time of the build', async () => {
    expect(await renderHome()).toContain('<time class="clock">--:--</time>');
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
