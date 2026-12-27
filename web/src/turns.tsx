import type { ReactNode } from 'react';
import { Cow, Drawing, Photo, Poster, Sticker, Video, Voice } from './drawings.js';
import type { Language, Texts } from './language.js';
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

type Turn = { asked: string; answer: ReactNode };

const write = (language: Language): Turn[] => {
  const say = (pt: string, en: string) => ({ pt, en })[language];
  return [
    {
      asked: say(',figurinha', ',sticker'),
      answer: (
        <>
          <div className="before-after">
            <Photo />
            &gt;&gt;
            <Sticker />
          </div>
          <p>{say('Sua foto virou figurinha.', 'Your photo became a sticker.')}</p>
        </>
      ),
    },
    {
      asked: say(',placar', ',score'),
      answer: (
        <>
          <p>{say('🔥 Ao Vivo', '🔥 Live')}</p>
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
      asked: say(',baixar https://youtu.be/vaca', ',dl https://youtu.be/cow'),
      answer: (
        <>
          <Video />
          <p>{say('O vídeo chega direto no grupo.', 'The video arrives in the group.')}</p>
        </>
      ),
    },
    {
      asked: say(',moeda', ',currency'),
      answer: (
        <Table
          rows={[
            [say('💵 Dólar', '💵 Dollar'), 'R$ 5,12'],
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
          <p>{say('🐶 Vira-lata caramelo', '🐶 A caramel mutt')}</p>
        </>
      ),
    },
    {
      asked: say(',horóscopo leão', ',horoscope leo'),
      answer: (
        <>
          <p>{say('♌ Leão (23/07 a 22/08)', '♌ Leo (Jul 23 to Aug 22)')}</p>
          <p>
            {say(
              'Hoje você ganha a discussão do grupo, mas perde a hora.',
              'Today you win the argument in the group, but you oversleep.',
            )}
          </p>
        </>
      ),
    },
    {
      asked: say(',carta', ',card'),
      answer: (
        <>
          <Drawing rows={card} />
          <p>{say('Era essa sua carta? 😏', 'Was this your card? 😏')}</p>
        </>
      ),
    },
    {
      asked: say(',áudio bom dia, grupo', ',áudio good morning, group'),
      answer: (
        <>
          <Voice />
          <p>{say('Seu texto virou áudio.', 'Your text became speech.')}</p>
        </>
      ),
    },
    {
      asked: say(',bandeira', ',flag'),
      answer: (
        <>
          <Drawing rows={flag} />
          <p>{say('Brasil 🇧🇷', 'Brazil 🇧🇷')}</p>
        </>
      ),
    },
    {
      asked: say(',fato', ',fact'),
      answer: (
        <>
          <p>{say('FATO 🤓☝️', 'FACT 🤓☝️')}</p>
          <p>
            {say(
              'As vacas têm melhores amigas e ficam estressadas longe delas.',
              'Cows have best friends, and get stressed away from them.',
            )}
          </p>
        </>
      ),
    },
    {
      asked: say(',cerveja', ',beer'),
      answer: (
        <>
          <Drawing rows={beer} />
          <p>{say('🍺 Uma gelada pra sexta', '🍺 A cold one for Friday')}</p>
        </>
      ),
    },
    {
      asked: say(',tabela', ',table'),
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
      asked: say(',filme', ',movie'),
      answer: (
        <>
          <Poster />
          <p>{say('⭐ 9,8 | A Vaca Que Dançava', '⭐ 9.8 | The Dancing Cow')}</p>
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
          <p>{say('🎲 1º prêmio: 4398. Deu vaca!', '🎲 1st prize: 4398. It was the cow!')}</p>
        </>
      ),
    },
    {
      asked: say(',lua', ',moon'),
      answer: (
        <>
          <Drawing rows={moon} />
          <p>{say('🌒 Lua crescente, 38% iluminada', '🌒 Waxing moon, 38% lit')}</p>
        </>
      ),
    },
  ];
};

/** What a visitor sees the bot do, one after the other. Pictures and texts take turns. */
export const turns: Texts<Turn[]> = { pt: write('pt'), en: write('en') };
