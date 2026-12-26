import { Outlet } from 'react-router';
import Taskbar from './ui/Taskbar.js';
import { useLoginLink } from './useLoginLink.js';

export default function Layout() {
  useLoginLink();
  return (
    <>
      <main>
        <Outlet />
      </main>
      <Taskbar />
    </>
  );
}
