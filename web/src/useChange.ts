import { useState } from 'react';
import { useRevalidator } from 'react-router';

const refusals: Record<number, string> = {
  401: 'Sua sessão acabou. Entra de novo pelo ,login.',
  403: 'Você não pode mais mudar isso neste grupo.',
  429: 'Muitas mudanças seguidas. Espera um minuto.',
};

// Runs one change at a time, then reads the page's data again, whatever the answer was.
// A page may word a refusal its own way.
export function useChange(ownRefusals: Record<number, string> = {}) {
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
    const refusal = words[answer?.response.status ?? 0] ?? 'Não deu certo. Tenta de novo.';
    setProblem(accepted ? '' : refusal);
    await revalidate();
    setBusy(false);
    return accepted;
  };
  return { busy, problem, change };
}
