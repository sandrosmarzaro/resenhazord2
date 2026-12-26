import { cleanup } from '@testing-library/react';
import { server } from './server.js';

// Not in beforeAll: the API client keeps the fetch it finds when it is imported.
server.listen({ onUnhandledFrame: 'error' });

afterEach(() => {
  cleanup();
  server.resetHandlers();
});
afterAll(() => server.close());
