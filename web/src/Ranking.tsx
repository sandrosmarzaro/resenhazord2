import type { components } from './api/schema.js';

import { tags, useLanguage } from './language.js';

type Tally = components['schemas']['Tally'];

const texts = {
  pt: { nothing: 'Nada ainda.', unknown: 'Não informado' },
  en: { nothing: 'Nothing yet.', unknown: 'Not informed' },
};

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
  const language = useLanguage();
  const say = texts[language];
  if (tallies.length === 0) return <p>{say.nothing}</p>;
  const most = Math.max(...tallies.map(({ count }) => count));
  return (
    <ol className="ranking" aria-label={title}>
      {tallies.map(({ name, count }) => (
        <li key={name}>
          <span>{name ? display(name) : say.unknown}</span>{' '}
          <strong>{count.toLocaleString(tags[language])}</strong>
          <div className="meter">
            <div style={{ width: `${(100 * count) / most}%` }} />
          </div>
        </li>
      ))}
    </ol>
  );
}
