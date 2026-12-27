import { StrictMode } from 'react';
import { createRoot } from 'react-dom/client';
import { RouterProvider } from 'react-router/dom';
import { createPanelRouter } from './router.js';
import './styles.css';

const router = createPanelRouter();

function start() {
  createRoot(document.getElementById('root')!).render(
    <StrictMode>
      <RouterProvider router={router} />
    </StrictMode>,
  );
}

// The home is already in the HTML, and rendering before its data is in would blank it.
if (router.state.initialized) {
  start();
} else {
  const stop = router.subscribe(({ initialized }) => {
    if (!initialized) return;
    stop();
    start();
  });
}
