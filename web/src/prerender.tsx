import { renderToStaticMarkup } from 'react-dom/server';
import {
  createStaticHandler,
  createStaticRouter,
  StaticRouterProvider,
  type StaticHandlerContext,
} from 'react-router';
import Layout from './Layout.js';
import Home from './pages/Home.js';

// What only the API knows stays out, and shows up in the browser.
const routes = [
  {
    Component: Layout,
    children: [{ path: '/', Component: Home, loader: () => ({ ranking: [], chat: undefined }) }],
  },
];

/** The home as a page that needs no JavaScript, for crawlers and for the first paint. */
export async function renderHome() {
  const { query, dataRoutes } = createStaticHandler(routes);
  // Only a loader that redirects answers with a Response, and none here does.
  const context = (await query(
    new Request('https://resenhazord.smarzaro.dev/'),
  )) as StaticHandlerContext;
  const router = createStaticRouter(dataRoutes, context);
  return renderToStaticMarkup(
    <StaticRouterProvider router={router} context={context} hydrate={false} />,
  );
}
