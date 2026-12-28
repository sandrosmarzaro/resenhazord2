import { useState } from 'react';
import { useRevalidator } from 'react-router';
import { useTexts, type Texts } from './language.js';

const texts: Texts<{ failed: string; refusals: Record<number, string> }> = {
  pt: {
    failed: 'Não deu certo. Tenta de novo.',
    refusals: {
      401: 'Sua sessão acabou. Entra de novo pelo ,login.',
      403: 'Você não pode mais mudar isso neste grupo.',
      429: 'Muitas mudanças seguidas. Espera um minuto.',
    },
  },
  en: {
    failed: 'It did not work. Try again.',
    refusals: {
      401: 'Your session is over. Sign in again with ,login.',
      403: 'You can no longer change this in this group.',
      429: 'Too many changes in a row. Wait a minute.',
    },
  },
};

// Runs one change at a time, then reads the page's data again, whatever the answer was.
// A page may word a refusal its own way.
export function useChange(ownRefusals: Record<number, string> = {}) {
  const { failed, refusals } = useTexts(texts);
  const { revalidate } = useRevalidator();
  const [busy, setBusy] = useState(false);
  const [problem, setProblem] = useState('');

  const change = async (
    request: () => Promise<{ response: Response }>,
    itsRefusals: Record<number, string> = {},
  ) => {
    setBusy(true);
    const answer = await request().catch(() => undefined);
    const accepted = answer?.response.ok ?? false;
    const words = { ...refusals, ...ownRefusals, ...itsRefusals };
    const refusal = words[answer?.response.status ?? 0] ?? failed;
    setProblem(accepted ? '' : refusal);
    await revalidate();
    setBusy(false);
    return accepted;
  };
  return { busy, problem, change };
}
