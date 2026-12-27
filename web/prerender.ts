import { runnerImport, type Plugin } from 'vite';

const load = async () =>
  (await runnerImport<typeof import('./src/prerender.js')>('./src/prerender.tsx')).module;

/**
 * Writes each public page ready to read, in both languages, their sitemap and the same in plain
 * text for assistants. The empty shell stays for the screens behind a login and for the unknown
 * addresses.
 */
export function prerender(): Plugin {
  return {
    name: 'prerender',
    apply: 'build',
    enforce: 'post',
    async generateBundle(_options, bundle) {
      const index = bundle['index.html'];
      if (index?.type !== 'asset') throw new Error('The build has no index.html');
      const shell = index.source.toString();
      const write = (fileName: string, source: string) =>
        this.emitFile({ type: 'asset', fileName, source });

      const { pages, renderPage, renderSitemap, texts } = await load();
      write('app.html', shell);
      write('404.html', shell);
      write('sitemap.xml', renderSitemap());
      for (const [fileName, text] of texts) write(fileName, text);
      for (const page of pages) {
        const html = await renderPage(shell, page);
        if (page.path === '/') index.source = html;
        else write(`${page.path.slice(1)}.html`, html);
      }
    },
  };
}
