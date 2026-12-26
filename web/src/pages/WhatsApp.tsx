import { useEffect } from 'react';
import { redirect, useLoaderData, useRevalidator } from 'react-router';
import type { components } from '../api/schema.js';
import { api } from '../api/client.js';
import Page from '../Page.js';
import { useChange } from '../useChange.js';

const POLLING_MS = 3000;

const titles: Record<components['schemas']['LinkStatus'], string> = {
  open: 'O WhatsApp está conectado',
  lost: 'O WhatsApp caiu',
  pairing: 'Conectando o WhatsApp',
  unknown: 'O WhatsApp ainda não deu notícia',
};

export async function whatsappLoader() {
  const { data, response } = await api.GET('/v1/ops/whatsapp');
  if (data) return data;
  if (response.status === 401) return redirect('/ops');
  if (response.status === 404) return null;
  throw response;
}

const when = new Intl.DateTimeFormat('pt-BR', { dateStyle: 'short', timeStyle: 'short' });

export default function WhatsApp() {
  const link = useLoaderData<typeof whatsappLoader>();
  const { busy, problem, change } = useChange();
  const { revalidate } = useRevalidator();
  const pairing = link?.status === 'pairing';

  useEffect(() => {
    if (!pairing) return;
    const timer = setInterval(() => void revalidate(), POLLING_MS);
    return () => clearInterval(timer);
  }, [pairing, revalidate]);

  if (!link) {
    return (
      <Page of="owner" title="O bot está sem WhatsApp">
        <p>Esta instalação não usa o WhatsApp.</p>
      </Page>
    );
  }
  return (
    <Page of="owner" title={titles[link.status]}>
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
    </Page>
  );
}
