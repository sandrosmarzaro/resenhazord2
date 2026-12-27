import react from '@vitejs/plugin-react';
import { defineConfig } from 'vitest/config';
import { prerender } from './prerender.js';

export default defineConfig({
  plugins: [react(), prerender()],
  // The policy in public/_headers refuses data: addresses.
  build: { assetsInlineLimit: 0, rolldownOptions: { input: ['index.html', 'app.html'] } },
  // One origin in development, so the session cookie works without CORS.
  server: { proxy: { '/v1': 'http://localhost:8000' } },
  test: {
    globals: true,
    environment: 'jsdom',
    include: ['tests/**/*.test.tsx'],
    setupFiles: ['tests/setup.ts'],
    coverage: {
      provider: 'v8',
      // Repo-root paths (web/src/...), so diff-cover matches the git diff.
      reporter: ['text', ['lcov', { projectRoot: '..' }], ['cobertura', { projectRoot: '..' }]],
      include: ['src/**/*.{ts,tsx}'],
      exclude: ['src/main.tsx', 'src/**/*.d.ts'],
    },
  },
});
