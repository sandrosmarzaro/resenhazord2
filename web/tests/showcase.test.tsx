import { act, fireEvent, render, screen } from '@testing-library/react';
import Showcase from '../src/Showcase.js';

const asked = () => screen.getAllByRole('listitem').map((turn) => turn.firstChild?.textContent);
const pass = (seconds: number) => act(() => vi.advanceTimersByTime(seconds * 1000));

const STICKER = 'C:\\RESENHA>,figurinha';
const DOWNLOAD = 'C:\\RESENHA>,baixar https://youtu.be/vaca';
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
    render(<Showcase />);

    const seen = [asked()];
    for (let turn = 0; turn < 3; turn++) {
      pass(7);
      seen.push(asked());
    }

    expect(seen).toEqual([[STICKER], [STICKER, DOWNLOAD], [DOWNLOAD, SCORE], [SCORE, STICKER]]);
  });

  it('waits while someone points at it', () => {
    render(<Showcase />);

    fireEvent.pointerEnter(screen.getByRole('list'));
    pass(60);
    expect(asked()).toEqual([STICKER]);

    fireEvent.pointerLeave(screen.getByRole('list'));
    pass(7);
    expect(asked()).toEqual([STICKER, DOWNLOAD]);
  });

  it('stands still for who asks for less motion', () => {
    vi.spyOn(window, 'matchMedia').mockReturnValue({ matches: true } as MediaQueryList);
    render(<Showcase />);

    pass(60);

    expect(asked()).toEqual([STICKER]);
  });
});
