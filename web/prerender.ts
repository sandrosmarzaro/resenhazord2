import { runnerImport, type Plugin } from 'vite';

const ROOT = '<div id="root"></div>';

/** Writes the home into index.html, and the page Cloudflare answers unknown addresses with. */
export function prerender(): Plugin {
  return {
    name: 'prerender',
    apply: 'build',
    enforce: 'post',
    transformIndexHtml: {
      order: 'post',
      async handler(html, { path }) {
        if (path !== '/index.html') return html;
        const { module } =
          await runnerImport<typeof import('./src/prerender.js')>('./src/prerender.tsx');
        const home = await module.renderHome();
        return html.replace(ROOT, () => `<div id="root">${home}</div>`);
      },
    },
    generateBundle(_options, bundle) {
      const shell = bundle['app.html'];
      if (shell?.type !== 'asset') throw new Error('The build has no app.html');
      this.emitFile({ type: 'asset', fileName: '404.html', source: shell.source });
    },
  };
}
