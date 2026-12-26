import type { components } from './api/schema.js';

type Tally = components['schemas']['Tally'];

export type RankingProps = {
  label: string;
  tallies: Tally[];
  name?: (name: string) => string;
};

export default function Ranking({
  label: title,
  tallies,
  name: display = (name) => name,
}: RankingProps) {
  if (tallies.length === 0) return <p>Nada ainda.</p>;
  const most = Math.max(...tallies.map(({ count }) => count));
  return (
    <ol className="ranking" aria-label={title}>
      {tallies.map(({ name, count }) => (
        <li key={name}>
          <span>{name ? display(name) : 'Não informado'}</span>{' '}
          <strong>{count.toLocaleString('pt-BR')}</strong>
          <div className="meter">
            <div style={{ width: `${(100 * count) / most}%` }} />
          </div>
        </li>
      ))}
    </ol>
  );
}
