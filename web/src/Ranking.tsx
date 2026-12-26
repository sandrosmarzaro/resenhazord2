import type { components } from './api/schema.js';

type Tally = components['schemas']['Tally'];

export default function Ranking({
  title,
  tallies,
  label = (name) => name,
}: {
  title: string;
  tallies: Tally[];
  label?: (name: string) => string;
}) {
  return (
    <section>
      <h3>{title}</h3>
      {tallies.length === 0 && <p>Nada ainda.</p>}
      <ol className="ranking" aria-label={title}>
        {tallies.map(({ name, count }) => (
          <li key={name}>
            <span>{name ? label(name) : 'Não informado'}</span>{' '}
            <strong>{count.toLocaleString('pt-BR')}</strong>
          </li>
        ))}
      </ol>
    </section>
  );
}
