import { useEffect } from 'react';
import { useRevalidator } from 'react-router';
import type { components } from './api/schema.js';
import { api } from './api/client.js';
import GroupBox from './ui/GroupBox.js';
import { useChange } from './useChange.js';

const POLLING_MS = 3000;

type Link = components['schemas']['LinkState'];

const titles: Record<Link['status'], string> = {
  open: 'O WhatsApp está conectado',
  lost: 'O WhatsApp caiu',
  pairing: 'Conectando o WhatsApp',
  unknown: 'O WhatsApp ainda não deu notícia',
};

const when = new Intl.DateTimeFormat('pt-BR', { dateStyle: 'short', timeStyle: 'short' });

/** The bot's own session on WhatsApp, and the way to pair it again. */
export default function WhatsAppLink({ link }: { link: Link }) {
  const { busy, problem, change } = useChange();
  const { revalidate } = useRevalidator();
  const pairing = link.status === 'pairing';

  useEffect(() => {
    if (!pairing) return;
    const timer = setInterval(() => void revalidate(), POLLING_MS);
    return () => clearInterval(timer);
  }, [pairing, revalidate]);

  return (
    <GroupBox title={titles[link.status]}>
      {link.since && <p>Desde {when.format(new Date(link.since))}.</p>}
      {link.status === 'lost' && (
        <>
          <p>Conectar de novo apaga a sessão que caiu. Fica com o celular do bot na mão.</p>
          <button
            type="button"
            className="primary"
            disabled={busy}
            onClick={() => void change(() => api.POST('/v1/ops/whatsapp/repair'))}
          >
            Conectar de novo
          </button>
        </>
      )}
      {pairing && !link.pairing_code && <p>O código está chegando.</p>}
      {pairing && link.pairing_code && (
        <>
          <p>
            No celular do bot, abre Aparelhos conectados, Conectar um aparelho, Conectar com número
            de telefone, e digita:
          </p>
          <p className="terminal code">
            {link.pairing_code.slice(0, 4)}-{link.pairing_code.slice(4)}
          </p>
        </>
      )}
      <p role="alert">{problem}</p>
    </GroupBox>
  );
}
