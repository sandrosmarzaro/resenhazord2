import { Outlet } from 'react-router';
import { useLoginLink } from './useLoginLink.js';

export default function Layout() {
  useLoginLink();
  return (
    <div className="scene">
      <main>
        <Outlet />
      </main>
      <img className="mascot" src="/mascot.svg" alt="" />
    </div>
  );
}
