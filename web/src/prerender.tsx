import { renderToStaticMarkup } from 'react-dom/server';
import {
  createStaticHandler,
  createStaticRouter,
  StaticRouterProvider,
  type StaticHandlerContext,
} from 'react-router';
import { addressOf, commands } from './commands/catalog.js';
import { commandText, siteText } from './commands/text.js';
import Layout from './Layout.js';
import Command from './pages/Command.js';
import Commands, { COMMANDS_TEXT, COMMANDS_TITLE } from './pages/Commands.js';
import Home from './pages/Home.js';
import { SITE } from './site.js';

// What only the API knows stays out, and shows up in the browser.
const { query, dataRoutes } = createStaticHandler([
  {
    Component: Layout,
    children: [
      { path: '/', Component: Home, loader: () => ({ ranking: [], chat: undefined }) },
      { path: '/commands', Component: Commands },
      { path: '/commands/:slug', Component: Command },
    ],
  },
]);

type Written = { path: string; title: string; text: string };

/** The pages beside the home that crawlers read. */
export const pages: Written[] = [
  { path: '/commands', title: COMMANDS_TITLE, text: COMMANDS_TEXT },
  ...commands.map((command) => ({
    path: addressOf(command),
    title: command.title,
    text: command.text,
  })),
];

/** A page as it looks with no JavaScript, for crawlers and for the first paint. */
export async function renderBody(path: string) {
  // Only a loader that redirects answers with a Response, and none here does.
  const context = (await query(new Request(`${SITE}${path}`))) as StaticHandlerContext;
  const router = createStaticRouter(dataRoutes, context);
  return renderToStaticMarkup(
    <StaticRouterProvider router={router} context={context} hydrate={false} />,
  );
}

const crumb = (position: number, name: string, path: string) => ({
  '@type': 'ListItem',
  position,
  name,
  item: `${SITE}${path}`,
});

/** What the page says of itself to search engines and to who gets its link in a chat. */
export function renderHead({ path, title, text }: Written) {
  const trail = [crumb(1, 'Resenhazord', '/'), crumb(2, COMMANDS_TITLE, '/commands')];
  if (path !== '/commands') trail.push(crumb(3, title, path));
  const about = {
    '@context': 'https://schema.org',
    '@type': 'BreadcrumbList',
    itemListElement: trail,
  };
  return renderToStaticMarkup(
    <>
      <title>{`${title} | Resenhazord`}</title>
      <meta name="description" content={text} />
      <link rel="canonical" href={`${SITE}${path}`} />
      {path !== '/commands' && (
        <link rel="alternate" type="text/markdown" href={`${SITE}${path}.md`} />
      )}
      <meta property="og:site_name" content="Resenhazord" />
      <meta property="og:locale" content="pt_BR" />
      <meta property="og:type" content="website" />
      <meta property="og:title" content={title} />
      <meta property="og:description" content={text} />
      <meta property="og:url" content={`${SITE}${path}`} />
      <meta property="og:image" content={`${SITE}/card.png`} />
      <meta name="twitter:card" content="summary_large_image" />
      <script
        type="application/ld+json"
        dangerouslySetInnerHTML={{ __html: JSON.stringify(about) }}
      />
    </>,
  );
}

/** The same content in plain text, by file name, for assistants. */
export const texts: [fileName: string, text: string][] = [
  ['llms.txt', siteText()],
  ...commands.map((command): [string, string] => [
    `${addressOf(command).slice(1)}.md`,
    commandText(command),
  ]),
];

export const renderSitemap = () => `<?xml version="1.0" encoding="UTF-8"?>
<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">
${['/', ...pages.map(({ path }) => path)].map((path) => `  <url><loc>${SITE}${path}</loc></url>`).join('\n')}
</urlset>
`;
