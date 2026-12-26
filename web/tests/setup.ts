import { cleanup, configure } from '@testing-library/react';
import { server } from './server.js';

// The default of one second is too short on a busy machine.
configure({ asyncUtilTimeout: 4000 });

// Not in beforeAll: the API client keeps the fetch it finds when it is imported.
server.listen({ onUnhandledFrame: 'error' });

afterEach(() => {
  cleanup();
  server.resetHandlers();
});
afterAll(() => server.close());
