import { createBrowserRouter } from 'react-router';
import Layout from './Layout.js';
import Group, { groupLoader, logout } from './pages/Group.js';
import Home from './pages/Home.js';
import Login, { loginLoader } from './pages/Login.js';
import Ops, { opsLoader } from './pages/Ops.js';
import Unavailable from './pages/Unavailable.js';

export function createPanelRouter() {
  return createBrowserRouter([
    {
      Component: Layout,
      HydrateFallback: () => null,
      children: [
        {
          ErrorBoundary: Unavailable,
          children: [
            { path: '/', Component: Home },
            { path: '/painel', Component: Group, loader: groupLoader, action: logout },
            { path: '/login', Component: Login, loader: loginLoader },
            { path: '/ops', Component: Ops, loader: opsLoader },
            { path: '*', Component: Unavailable },
          ],
        },
      ],
    },
  ]);
}
