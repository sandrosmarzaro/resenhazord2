import { fireEvent, screen, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { http, HttpResponse } from 'msw';
import { open } from './open.js';
import { server } from './server.js';

const openHome = async () => {
  server.use(http.get('*/v1/public/ranking', () => HttpResponse.json([{ name: 'dl', count: 2 }])));
  open('/');
  await screen.findByRole('region', { name: 'Os mais usados do mês' });
};
const windowOf = (name: string) => screen.getByRole('region', { name });
const press = (name: string, control: string) =>
  userEvent.click(within(windowOf(name)).getByRole('button', { name: control }));

describe('a window', () => {
  it('folds into its title bar and unfolds', async () => {
    await openHome();

    await press('Resenhazord', 'Minimizar');
    expect(screen.queryByRole('link', { name: 'Chamar no WhatsApp' })).toBeNull();

    await press('Resenhazord', 'Minimizar');
    expect(screen.getByRole('link', { name: 'Chamar no WhatsApp' })).toBeTruthy();
  });

  it('fills the desktop and goes back to its size', async () => {
    await openHome();

    await press('Resenhazord', 'Maximizar');
    expect(windowOf('Resenhazord').className).toContain('maximized');

    await press('Resenhazord', 'Maximizar');
    expect(windowOf('Resenhazord').className).not.toContain('maximized');
  });

  it('comes to the front when pressed', async () => {
    await openHome();
    expect(windowOf('Prompt da resenha').className).toContain('back');

    fireEvent.pointerDown(windowOf('Prompt da resenha'));

    expect(windowOf('Prompt da resenha').className).not.toContain('back');
    expect(windowOf('Resenhazord').className).toContain('back');
  });

  it.each(['Resenhazord', 'Os mais usados do mês', 'Painel do grupo', 'Prompt da resenha'])(
    'closes %s until the home is opened again',
    async (name) => {
      await openHome();

      await press(name, 'Fechar');
      expect(screen.queryByRole('region', { name })).toBeNull();

      const taskbar = within(screen.getByRole('navigation', { name: 'Barra de tarefas' }));
      await userEvent.click(taskbar.getByRole('link', { name: 'Resenhazord' }));
      expect(await screen.findByRole('region', { name })).toBeTruthy();
    },
  );

  it('opens the commands again from their shortcut', async () => {
    await openHome();
    await press('Prompt da resenha', 'Fechar');

    await userEvent.click(screen.getByRole('button', { name: 'Comandos' }));

    expect(windowOf('Prompt da resenha').className).not.toContain('back');
  });

  it('takes no for an answer about the panel', async () => {
    await openHome();

    await press('Painel do grupo', 'Agora não');

    expect(screen.queryByRole('region', { name: 'Painel do grupo' })).toBeNull();
  });
});

describe('dragging a window', () => {
  beforeEach(() => {
    // jsdom has no pointer capture.
    Element.prototype.setPointerCapture = vi.fn();
  });

  const barOf = (name: string) => within(windowOf(name)).getByRole('banner', { hidden: true });
  const drag = (target: Element, pointerType: string, to: { clientX: number; clientY: number }) => {
    fireEvent.pointerDown(target, { pointerType, clientX: 100, clientY: 100 });
    fireEvent.pointerMove(target, to);
    fireEvent.pointerUp(target);
    fireEvent.pointerMove(target, { clientX: 500, clientY: 500 });
  };

  it('moves it by the title bar until the button is released', async () => {
    await openHome();

    drag(barOf('Resenhazord'), 'mouse', { clientX: 130, clientY: 90 });

    expect(windowOf('Resenhazord').style.translate).toBe('30px -10px');
  });

  it('keeps the title bar on the screen', async () => {
    await openHome();

    drag(barOf('Resenhazord'), 'mouse', { clientX: -400, clientY: 9000 });

    expect(windowOf('Resenhazord').style.translate).toBe(`-100px ${window.innerHeight - 100}px`);
  });

  it('leaves a finger free to scroll', async () => {
    await openHome();

    drag(barOf('Resenhazord'), 'touch', { clientX: 130, clientY: 90 });

    expect(windowOf('Resenhazord').style.translate).toMatch(/^0px/);
  });

  it('does not start from a control', async () => {
    await openHome();
    const control = within(windowOf('Resenhazord')).getByRole('button', { name: 'Maximizar' });

    drag(control, 'mouse', { clientX: 130, clientY: 90 });

    expect(windowOf('Resenhazord').style.translate).toMatch(/^0px/);
  });
});
