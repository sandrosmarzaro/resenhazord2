import type { components } from './api/schema.js';
import { commandName } from './names.js';

type HourTally = components['schemas']['HourTally'];

const DAY = Array.from({ length: 24 }, (_, hour) => hour);
const LEVELS = 5;

const times = (count: number) =>
  `${count.toLocaleString('pt-BR')} ${count === 1 ? 'vez' : 'vezes'}`;

/** Each command by the hour of the day, darker near its own peak. The total compares them. */
export default function HeatMap({ hours }: { hours: HourTally[] }) {
  if (hours.length === 0) return <p>Nada ainda. Os números chegam de hora em hora.</p>;
  const commands = new Map<string, Map<number, number>>();
  for (const { command, hour, count } of hours) {
    const counts = commands.get(command) ?? new Map<number, number>();
    commands.set(command, counts.set(hour, count));
  }
  const rows = [...commands]
    .map(([name, counts]) => ({
      name,
      counts,
      most: Math.max(...counts.values()),
      total: [...counts.values()].reduce((sum, count) => sum + count),
    }))
    .sort((one, other) => other.total - one.total);
  return (
    <div className="heat" role="region" aria-label="Mapa de calor" tabIndex={0}>
      <table>
        <caption>
          Hora de Brasília, cada comando na sua escala. Menos
          {Array.from({ length: LEVELS + 1 }, (_, level) => (
            <i key={level} data-level={level} />
          ))}
          mais
        </caption>
        <thead>
          <tr>
            <th scope="col">Comando</th>
            {DAY.map((hour) => (
              <th key={hour} scope="col">
                {hour}
              </th>
            ))}
            <th scope="col">Total</th>
          </tr>
        </thead>
        <tbody>
          {rows.map(({ name, counts, most, total }) => (
            <tr key={name}>
              <th scope="row">{commandName(name)}</th>
              {DAY.map((hour) => {
                const count = counts.get(hour) ?? 0;
                const label = `${commandName(name)} às ${hour}h: ${times(count)}`;
                return (
                  <td
                    key={hour}
                    data-level={Math.ceil((LEVELS * count) / most)}
                    title={label}
                    aria-label={label}
                  />
                );
              })}
              <td>{total.toLocaleString('pt-BR')}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}
