import { useEffect } from 'react';
import { useRevalidator } from 'react-router';
import type { components } from './api/schema.js';
import { api } from './api/client.js';
import { useMoment, useTexts, type Texts } from './language.js';
import GroupBox from './ui/GroupBox.js';
import { useChange } from './useChange.js';

const POLLING_MS = 3000;

type Link = components['schemas']['LinkState'];

const titles: Texts<Record<Link['status'], string>> = {
  pt: {
    open: 'O WhatsApp está conectado',
    lost: 'O WhatsApp caiu',
    pairing: 'Conectando o WhatsApp',
    unknown: 'O WhatsApp ainda não deu notícia',
  },
  en: {
    open: 'WhatsApp is connected',
    lost: 'WhatsApp went down',
    pairing: 'Connecting WhatsApp',
    unknown: 'No news from WhatsApp yet',
  },
};

const texts = {
  pt: {
    since: (moment: string) => `Desde ${moment}.`,
    warning: 'Conectar de novo apaga a sessão que caiu. Fica com o celular do bot na mão.',
    connect: 'Conectar de novo',
    coming: 'O código está chegando.',
    how: 'No celular do bot, abre Aparelhos conectados, Conectar um aparelho, Conectar com número de telefone, e digita:',
  },
  en: {
    since: (moment: string) => `Since ${moment}.`,
    warning: "Connecting again deletes the session that went down. Have the bot's phone at hand.",
    connect: 'Connect again',
    coming: 'The code is on its way.',
    how: "On the bot's phone, open Linked devices, Link a device, Link with phone number, and type:",
  },
};

/** The bot's own session on WhatsApp, and the way to pair it again. */
export default function WhatsAppLink({ link }: { link: Link }) {
  const say = useTexts(texts);
  const title = useTexts(titles)[link.status];
  const moment = useMoment();
  const { busy, problem, change } = useChange();
  const { revalidate } = useRevalidator();
  const pairing = link.status === 'pairing';

  useEffect(() => {
    if (!pairing) return;
    const timer = setInterval(() => void revalidate(), POLLING_MS);
    return () => clearInterval(timer);
  }, [pairing, revalidate]);

  return (
    <GroupBox title={title}>
      {link.since && <p>{say.since(moment(link.since))}</p>}
      {link.status === 'lost' && (
        <>
          <p>{say.warning}</p>
          <button
            type="button"
            className="primary"
            disabled={busy}
            onClick={() => void change(() => api.POST('/v1/ops/whatsapp/repair'))}
          >
            {say.connect}
          </button>
        </>
      )}
      {pairing && !link.pairing_code && <p>{say.coming}</p>}
      {pairing && link.pairing_code && (
        <>
          <p>{say.how}</p>
          <p className="terminal code">
            {link.pairing_code.slice(0, 4)}-{link.pairing_code.slice(4)}
          </p>
        </>
      )}
      <p role="alert">{problem}</p>
    </GroupBox>
  );
}
