import type { ReactNode } from 'react';
import { Cow, Drawing, Photo, Poster, Sticker, Video, Voice } from './drawings.js';
import { beer, card, dog, flag, moon } from './ui/art.js';

const Table = ({ rows }: { rows: string[][] }) => (
  <table>
    <tbody>
      {rows.map((cells) => (
        <tr key={cells[0]}>
          {cells.map((cell, column) => (
            <td key={column}>{cell}</td>
          ))}
        </tr>
      ))}
    </tbody>
  </table>
);

/** What a visitor sees the bot do, one after the other. Pictures and texts take turns. */
export const turns: { asked: string; answer: ReactNode }[] = [
  {
    asked: ',figurinha',
    answer: (
      <>
        <div className="before-after">
          <Photo />
          &gt;&gt;
          <Sticker />
        </div>
        <p>Sua foto virou figurinha.</p>
      </>
    ),
  },
  {
    asked: ',placar',
    answer: (
      <>
        <p>🔥 Ao Vivo</p>
        <Table
          rows={[
            ['Flamengo', '2 x 1', 'Palmeiras'],
            ['Grêmio', '0 x 0', 'Santos'],
          ]}
        />
      </>
    ),
  },
  {
    asked: ',baixar https://youtu.be/vaca',
    answer: (
      <>
        <Video />
        <p>O vídeo chega direto no grupo.</p>
      </>
    ),
  },
  {
    asked: ',moeda',
    answer: (
      <Table
        rows={[
          ['💵 Dólar', 'R$ 5,12'],
          ['💶 Euro', 'R$ 5,98'],
          ['🪙 Bitcoin', 'R$ 548.300,00'],
        ]}
      />
    ),
  },
  {
    asked: ',puppy',
    answer: (
      <>
        <Drawing rows={dog} />
        <p>🐶 Vira-lata caramelo</p>
      </>
    ),
  },
  {
    asked: ',horóscopo leão',
    answer: (
      <>
        <p>♌ Leão (23/07 a 22/08)</p>
        <p>Hoje você ganha a discussão do grupo, mas perde a hora.</p>
      </>
    ),
  },
  {
    asked: ',carta',
    answer: (
      <>
        <Drawing rows={card} />
        <p>Era essa sua carta? 😏</p>
      </>
    ),
  },
  {
    asked: ',áudio bom dia, grupo',
    answer: (
      <>
        <Voice />
        <p>Seu texto virou áudio.</p>
      </>
    ),
  },
  {
    asked: ',bandeira',
    answer: (
      <>
        <Drawing rows={flag} />
        <p>Brasil 🇧🇷</p>
      </>
    ),
  },
  {
    asked: ',fato',
    answer: (
      <>
        <p>FATO 🤓☝️</p>
        <p>As vacas têm melhores amigas e ficam estressadas longe delas.</p>
      </>
    ),
  },
  {
    asked: ',cerveja',
    answer: (
      <>
        <Drawing rows={beer} />
        <p>🍺 Uma gelada pra sexta</p>
      </>
    ),
  },
  {
    asked: ',tabela',
    answer: (
      <Table
        rows={[
          ['1º', 'Flamengo', '79'],
          ['2º', 'Palmeiras', '76'],
          ['3º', 'Cruzeiro', '70'],
          ['4º', 'Mirassol', '67'],
        ]}
      />
    ),
  },
  {
    asked: ',filme',
    answer: (
      <>
        <Poster />
        <p>⭐ 9,8 | A Vaca Que Dançava</p>
      </>
    ),
  },
  {
    asked: ',bicho',
    answer: (
      <>
        <svg width="96" height="80" viewBox="0 0 24 20" shapeRendering="crispEdges" aria-hidden>
          <Cow />
        </svg>
        <p>🎲 1º prêmio: 4398. Deu vaca!</p>
      </>
    ),
  },
  {
    asked: ',lua',
    answer: (
      <>
        <Drawing rows={moon} />
        <p>🌒 Lua crescente, 38% iluminada</p>
      </>
    ),
  },
];
