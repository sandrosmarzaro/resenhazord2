import { useState } from 'react';
import { useRevalidator } from 'react-router';

const refusals: Record<number, string> = {
  401: 'Sua sessão acabou. Entra de novo pelo ,login.',
  403: 'Você não pode mais mudar isso neste grupo.',
  429: 'Muitas mudanças seguidas. Espera um minuto.',
};

// Runs one change at a time, then reads the page's data again, whatever the answer was.
export function useChange() {
  const { revalidate } = useRevalidator();
  const [busy, setBusy] = useState(false);
  const [problem, setProblem] = useState('');

  const change = async (request: () => Promise<{ response: Response }>) => {
    setBusy(true);
    const answer = await request().catch(() => undefined);
    const refusal = refusals[answer?.response.status ?? 0] ?? 'Não deu certo. Tenta de novo.';
    setProblem(answer?.response.ok ? '' : refusal);
    await revalidate();
    setBusy(false);
  };
  return { busy, problem, change };
}
