import { renderToStaticMarkup } from 'react-dom/server';
import {
  createStaticHandler,
  createStaticRouter,
  StaticRouterProvider,
  type StaticHandlerContext,
} from 'react-router';
import { addressOf, commands, translate } from './commands/catalog.js';
import { commandText, siteText, textAddress } from './commands/text.js';
import { REPOSITORY } from './invites.js';
import { commandsIn, homeIn, languages, tags, type Language } from './language.js';
import Layout from './Layout.js';
import Command from './pages/Command.js';
import Commands, { aboutCommands } from './pages/Commands.js';
import Home from './pages/Home.js';
import { about, SITE } from './site.js';

// What only the API knows stays out, and shows up in the browser.
const loader = () => ({ ranking: [], chat: undefined });
const { query, dataRoutes } = createStaticHandler([
  {
    Component: Layout,
    children: languages.flatMap((language) => [
      { path: homeIn[language], Component: Home, loader },
      { path: commandsIn[language], Component: Commands },
      { path: `${commandsIn[language]}/:slug`, Component: Command },
    ]),
  },
]);

type Written = { language: Language; path: string; title: string; text: string };

/** Every page that crawlers read. */
export const pages: Written[] = languages.flatMap((language) => [
  { language, path: homeIn[language], ...about[language] },
  { language, path: commandsIn[language], ...aboutCommands[language] },
  ...commands[language].map((command) => ({
    language,
    path: addressOf(command),
    title: command.title,
    text: command.text,
  })),
]);

/** A page as it looks with no JavaScript, for crawlers and for the first paint. */
export async function renderBody(path: string) {
  // Only a loader that redirects answers with a Response, and none here does.
  const context = (await query(new Request(`${SITE}${path}`))) as StaticHandlerContext;
  const router = createStaticRouter(dataRoutes, context);
  return renderToStaticMarkup(
    <StaticRouterProvider router={router} context={context} hydrate={false} />,
  );
}

const isHome = ({ language, path }: Written) => path === homeIn[language];
const isCommand = (page: Written) => !isHome(page) && page.path !== commandsIn[page.language];

/** The way to the page, from the home. */
function trailOf(page: Written) {
  const { language, path, title } = page;
  const steps = [
    ['Resenhazord', homeIn[language]],
    [aboutCommands[language].title, commandsIn[language]],
    ...(isCommand(page) ? [[title, path]] : []),
  ];
  return {
    '@context': 'https://schema.org',
    '@type': 'BreadcrumbList',
    itemListElement: steps.map(([name, address], index) => ({
      '@type': 'ListItem',
      position: index + 1,
      name,
      item: `${SITE}${address}`,
    })),
  };
}

/** The site and the bot, which are the same in both languages. */
const thingsOf = ({ language, path, text }: Written) => ({
  '@context': 'https://schema.org',
  '@graph': [
    {
      '@type': 'WebSite',
      '@id': `${SITE}/#site`,
      url: `${SITE}/`,
      name: 'Resenhazord',
      inLanguage: Object.values(tags),
    },
    {
      '@type': 'SoftwareApplication',
      '@id': `${SITE}/#bot`,
      name: 'Resenhazord',
      description: text,
      url: `${SITE}${path}`,
      image: `${SITE}/card.png`,
      applicationCategory: 'EntertainmentApplication',
      operatingSystem: 'WhatsApp, Discord, Telegram',
      // What the bot replies in, whatever the page is in.
      inLanguage: tags.pt,
      isAccessibleForFree: true,
      offers: { '@type': 'Offer', price: '0', priceCurrency: language === 'pt' ? 'BRL' : 'USD' },
      sameAs: [REPOSITORY, 'https://t.me/resenhazord_bot'],
    },
  ],
});

/** What the page says of itself to search engines and to who gets its link in a chat. */
export function renderHead(page: Written) {
  const { language, path, title, text } = page;
  const known = isHome(page) ? thingsOf(page) : trailOf(page);
  const plain = isHome(page) ? textAddress[language] : `${path}.md`;
  return renderToStaticMarkup(
    <>
      <title>{isHome(page) ? title : `${title} | Resenhazord`}</title>
      <meta name="description" content={text} />
      <link rel="canonical" href={`${SITE}${path}`} />
      {languages.map((other) => (
        <link
          key={other}
          rel="alternate"
          hrefLang={tags[other]}
          href={`${SITE}${translate(path, other)}`}
        />
      ))}
      <link rel="alternate" hrefLang="x-default" href={`${SITE}${translate(path, 'en')}`} />
      {path !== commandsIn[language] && (
        <link rel="alternate" type="text/markdown" href={`${SITE}${plain}`} />
      )}
      <meta property="og:site_name" content="Resenhazord" />
      <meta property="og:locale" content={tags[language].replace('-', '_')} />
      <meta property="og:type" content="website" />
      <meta property="og:title" content={title} />
      <meta property="og:description" content={text} />
      <meta property="og:url" content={`${SITE}${path}`} />
      <meta property="og:image" content={`${SITE}/card.png`} />
      <meta property="og:image:width" content="1200" />
      <meta property="og:image:height" content="630" />
      <meta name="twitter:card" content="summary_large_image" />
      <script
        type="application/ld+json"
        dangerouslySetInnerHTML={{ __html: JSON.stringify(known) }}
      />
    </>,
  );
}

/** The same content in plain text, by file name, for assistants. */
export const texts: [fileName: string, text: string][] = languages.flatMap((language) => [
  [textAddress[language].slice(1), siteText(language)] as [string, string],
  ...commands[language].map((command): [string, string] => [
    `${addressOf(command).slice(1)}.md`,
    commandText(command),
  ]),
]);

export const renderSitemap = () => `<?xml version="1.0" encoding="UTF-8"?>
<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">
${pages.map(({ path }) => `  <url><loc>${SITE}${path}</loc></url>`).join('\n')}
</urlset>
`;

/** The page in the empty shell of the site. */
export async function renderPage(shell: string, page: Written) {
  const parts = {
    '<html lang="pt-BR">': `<html lang="${tags[page.language]}">`,
    '<title>Resenhazord</title>': renderHead(page),
    '<div id="root"></div>': `<div id="root">${await renderBody(page.path)}</div>`,
  };
  return Object.entries(parts).reduce(
    (html, [empty, full]) => html.replace(empty, () => full),
    shell,
  );
}
