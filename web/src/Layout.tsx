import { Outlet } from 'react-router';
import Taskbar from './ui/Taskbar.js';
import { useArrival } from './useArrival.js';
import { useLoginLink } from './useLoginLink.js';

export default function Layout() {
  useLoginLink();
  const main = useArrival();
  return (
    <>
      <main ref={main} tabIndex={-1}>
        <Outlet />
      </main>
      <Taskbar />
    </>
  );
}
