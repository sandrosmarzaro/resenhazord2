import { runnerImport, type Plugin } from 'vite';

const ROOT = '<div id="root"></div>';
const TITLE = '<title>Resenhazord</title>';

const load = async () =>
  (await runnerImport<typeof import('./src/prerender.js')>('./src/prerender.tsx')).module;

const fill = (html: string, body: string) =>
  html.replace(ROOT, () => `<div id="root">${body}</div>`);

/**
 * Writes the home and the page of each command ready to read, their sitemap, the same in plain text for
 * assistants, and the page
 * Cloudflare answers unknown addresses with.
 */
export function prerender(): Plugin {
  return {
    name: 'prerender',
    apply: 'build',
    enforce: 'post',
    transformIndexHtml: {
      order: 'post',
      async handler(html, { path }) {
        if (path !== '/index.html') return html;
        const { renderBody } = await load();
        return fill(html, await renderBody('/'));
      },
    },
    async generateBundle(_options, bundle) {
      const app = bundle['app.html'];
      if (app?.type !== 'asset') throw new Error('The build has no app.html');
      const shell = app.source.toString();
      const write = (fileName: string, source: string) =>
        this.emitFile({ type: 'asset', fileName, source });

      const { pages, renderBody, renderHead, renderSitemap, texts } = await load();
      write('404.html', shell);
      write('sitemap.xml', renderSitemap());
      for (const [fileName, text] of texts) write(fileName, text);
      for (const page of pages) {
        const html = shell.replace(TITLE, () => renderHead(page));
        write(`${page.path.slice(1)}.html`, fill(html, await renderBody(page.path)));
      }
    },
  };
}
