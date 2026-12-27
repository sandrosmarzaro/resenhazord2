import { createBrowserRouter, redirect } from 'react-router';
import Administration, { ADMINISTRATION, administrationLoader } from './Administration.js';
import Layout from './Layout.js';
import Announcements, { announcementsLoader } from './pages/Announcements.js';
import Audit, { auditLoader } from './pages/Audit.js';
import Chats, { chatsLoader } from './pages/Chats.js';
import Command from './pages/Command.js';
import Commands from './pages/Commands.js';
import Curation, { curationLoader } from './pages/Curation.js';
import DeadLetters, { deadLettersLoader } from './pages/DeadLetters.js';
import Flags, { flagsLoader } from './pages/Flags.js';
import Group, { groupLoader, logout } from './pages/Group.js';
import Groups, { chooseGroup, groupsLoader } from './pages/Groups.js';
import Health, { healthLoader } from './pages/Health.js';
import Home, { homeLoader } from './pages/Home.js';
import Login, { loginLoader } from './pages/Login.js';
import Ops, { opsLoader } from './pages/Ops.js';
import People, { peopleLoader } from './pages/People.js';
import Stats, { statsLoader } from './pages/Stats.js';
import Suggest, { suggestLoader } from './pages/Suggest.js';
import Traffic, { trafficLoader } from './pages/Traffic.js';
import Usage, { usageLoader } from './pages/Usage.js';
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
            { path: '/', Component: Home, loader: homeLoader },
            { path: '/panel', Component: Group, loader: groupLoader, action: logout },
            {
              path: '/panel/groups',
              Component: Groups,
              loader: groupsLoader,
              action: chooseGroup,
            },
            { path: '/panel/stats', Component: Stats, loader: statsLoader },
            { path: '/panel/suggest', Component: Suggest, loader: suggestLoader },
            { path: '/commands', Component: Commands },
            { path: '/commands/:slug', Component: Command },
            { path: '/en', Component: Home, loader: homeLoader },
            { path: '/en/commands', Component: Commands },
            { path: '/en/commands/:slug', Component: Command },
            { path: '/login', Component: Login, loader: loginLoader },
            {
              id: ADMINISTRATION,
              Component: Administration,
              loader: administrationLoader,
              children: [
                { path: '/ops', Component: Ops, loader: opsLoader },
                { path: '/ops/access', Component: Traffic, loader: trafficLoader },
                // Where the pairing was before, and saved links still point.
                { path: '/ops/whatsapp', loader: () => redirect('/ops') },
                { path: '/ops/dlq', Component: DeadLetters, loader: deadLettersLoader },
                { path: '/ops/flags', Component: Flags, loader: flagsLoader },
                { path: '/ops/people', Component: People, loader: peopleLoader },
                { path: '/ops/chats', Component: Chats, loader: chatsLoader },
                {
                  path: '/ops/announcements',
                  Component: Announcements,
                  loader: announcementsLoader,
                },
                { path: '/ops/health', Component: Health, loader: healthLoader },
                { path: '/ops/usage', Component: Usage, loader: usageLoader },
                { path: '/ops/audit', Component: Audit, loader: auditLoader },
                { path: '/ops/curation', Component: Curation, loader: curationLoader },
              ],
            },
            { path: '*', Component: Unavailable },
          ],
        },
      ],
    },
  ]);
}
