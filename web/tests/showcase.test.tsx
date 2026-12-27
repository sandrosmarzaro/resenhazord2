import { act, fireEvent, render, screen } from '@testing-library/react';
import { MemoryRouter } from 'react-router';
import Showcase from '../src/Showcase.js';
import { turns } from '../src/turns.js';

const asked = () => screen.getAllByRole('listitem').map((turn) => turn.firstChild?.textContent);
const pass = (seconds: number) => act(() => vi.advanceTimersByTime(seconds * 1000));

const STICKER = 'C:\\RESENHA>,figurinha';
const SCORE = 'C:\\RESENHA>,placar';

describe('showcase', () => {
  beforeEach(() => {
    vi.useFakeTimers();
  });
  afterEach(() => {
    vi.useRealTimers();
    vi.restoreAllMocks();
  });

  it('plays the examples over and over', () => {
    render(<Showcase />, { wrapper: MemoryRouter });

    expect(asked()).toEqual([STICKER]);
    pass(7);
    expect(asked()).toEqual([STICKER, SCORE]);

    turns.pt.slice(1).forEach(() => pass(7));

    expect(asked().at(-1)).toBe(STICKER);
  });

  it('waits while someone points at it', () => {
    render(<Showcase />, { wrapper: MemoryRouter });

    fireEvent.pointerEnter(screen.getByRole('list'));
    pass(60);
    expect(asked()).toEqual([STICKER]);

    fireEvent.pointerLeave(screen.getByRole('list'));
    pass(7);
    expect(asked()).toEqual([STICKER, SCORE]);
  });

  it('stands still for who asks for less motion', () => {
    vi.spyOn(window, 'matchMedia').mockReturnValue({ matches: true } as MediaQueryList);
    render(<Showcase />, { wrapper: MemoryRouter });

    pass(60);

    expect(asked()).toEqual([STICKER]);
  });
});
