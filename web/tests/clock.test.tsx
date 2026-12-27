import { act, render, screen } from '@testing-library/react';
import { MemoryRouter } from 'react-router';
import Clock from '../src/ui/Clock.js';

describe('clock', () => {
  // On its own: a whole page loads in its own time, which fake timers don't wait for.
  it('tells the time, and keeps telling it', () => {
    vi.useFakeTimers({ now: new Date(2026, 11, 26, 16, 20) });
    onTestFinished(() => void vi.useRealTimers());
    render(<Clock />, { wrapper: MemoryRouter });
    expect(screen.getByText('16:20')).toBeTruthy();

    act(() => void vi.advanceTimersByTime(60_000));

    expect(screen.getByText('16:21')).toBeTruthy();
  });
});
