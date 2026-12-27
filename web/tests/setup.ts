import { cleanup, configure } from '@testing-library/react';
import { server } from './server.js';

// The default of one second is too short on a busy machine.
configure({ asyncUtilTimeout: 4000 });

// jsdom draws nothing, so it has none of these.
HTMLDialogElement.prototype.showModal = function () {
  this.open = true;
};
HTMLDialogElement.prototype.close = function () {
  if (!this.open) return;
  this.open = false;
  this.dispatchEvent(new Event('close'));
};
Element.prototype.scrollIntoView = () => {};
window.scrollTo = () => {};
window.matchMedia = (media) =>
  Object.assign(new EventTarget(), { media, matches: false }) as MediaQueryList;

// Not in beforeAll: the API client keeps the fetch it finds when it is imported.
server.listen({ onUnhandledFrame: 'error' });

afterEach(() => {
  cleanup();
  server.resetHandlers();
});
afterAll(() => server.close());
