import { render } from '@testing-library/react';
import { RouterProvider } from 'react-router/dom';
import { createPanelRouter } from '../src/router.js';

export function open(address: string) {
  window.history.replaceState(null, '', address);
  const router = createPanelRouter();
  // Every live router follows the address bar, so one left over would take the next link.
  onTestFinished(() => router.dispose());
  render(<RouterProvider router={router} />);
}
