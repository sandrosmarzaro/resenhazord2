import { useEffect } from 'react';
import { Outlet } from 'react-router';
import { tags, useTexts } from './language.js';
import Taskbar from './ui/Taskbar.js';
import { useArrival } from './useArrival.js';
import { useLoginLink } from './useLoginLink.js';

export default function Layout() {
  useLoginLink();
  const main = useArrival();
  const tag = useTexts(tags);
  useEffect(() => {
    document.documentElement.lang = tag;
  }, [tag]);
  return (
    <>
      <main ref={main} tabIndex={-1}>
        <Outlet />
      </main>
      <Taskbar />
    </>
  );
}
