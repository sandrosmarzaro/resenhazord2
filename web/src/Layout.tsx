import { Outlet } from 'react-router';

export default function Layout() {
  return (
    <div className="scene">
      <main>
        <Outlet />
      </main>
      <img className="moai" src="/moai.svg" alt="" />
    </div>
  );
}
