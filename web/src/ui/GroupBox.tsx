import type { ReactNode } from 'react';

export default function GroupBox({ title, children }: { title: string; children: ReactNode }) {
  return (
    <section className="group-box">
      <h2>{title}</h2>
      {children}
    </section>
  );
}
