import { screen } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { http, HttpResponse } from 'msw';
import type { components } from '../src/api/schema.js';
import { open } from './open.js';
import { server } from './server.js';

type Item = components['schemas']['CurationItem'];

const unsure: Item = {
  id: '0f0e0d0c-0000-4000-8000-000000000001',
  source: 'low_confidence',
  text: 'toca <b>rock</b>',
  command: ',música rock',
  confidence: 0.42,
  day: '2026-12-26',
};
const denied: Item = {
  ...unsure,
  id: '0f0e0d0c-0000-4000-8000-000000000002',
  source: 'denied',
  text: 'manda um carro',
  command: ',fipe',
  confidence: null,
};

function pending(items: Item[], status = 204) {
  const left = [...items];
  const writes: string[] = [];
  const write = async ({ request }: { request: Request }) => {
    const path = new URL(request.url).pathname.replace('/v1/curation/items/', '');
    writes.push(`${request.method} ${path} ${await request.text()}`.trim());
    if (status === 204) left.splice(0, 1);
    return new HttpResponse(null, { status });
  };
  server.use(
    http.get('*/v1/curation/items', () => HttpResponse.json(left)),
    http.post('*/v1/curation/items/:id/approve', write),
    http.delete('*/v1/curation/items/:id', write),
  );
  open('/ops/curation');
  return writes;
}

const click = async (name: string) => userEvent.click(await screen.findByRole('button', { name }));

describe('curation', () => {
  it('shows each request as plain text, with where it came from', async () => {
    pending([unsure, denied]);

    const [first, second] = await screen.findAllByRole('listitem');

    expect(first!.textContent).toContain(
      'toca <b>rock</b>O bot ficou na dúvida, 42% de certeza, 26/12/2026',
    );
    expect(second!.textContent).toContain('O bot errou, 26/12/2026A pessoa disse não para ,fipe');
  });

  it('approves the command of the item', async () => {
    const writes = pending([unsure]);

    await click(`Aprovar: ${unsure.text}`);

    expect(await screen.findByText('Nada para olhar.')).toBeTruthy();
    expect(writes).toEqual([`POST ${unsure.id}/approve {"command":",música rock"}`]);
  });

  it('asks for the right command of a denied one', async () => {
    const writes = pending([denied]);
    const input = await screen.findByRole<HTMLInputElement>('textbox');
    expect([input.value, input.required]).toEqual(['', true]);

    await userEvent.type(input, ',carro');
    await click(`Aprovar: ${denied.text}`);

    await vi.waitFor(() =>
      expect(writes).toEqual([`POST ${denied.id}/approve {"command":",carro"}`]),
    );
  });

  it('refuses an item', async () => {
    const writes = pending([unsure]);

    await click(`Recusar: ${unsure.text}`);

    expect(await screen.findByText('Nada para olhar.')).toBeTruthy();
    expect(writes).toEqual([`DELETE ${unsure.id}`]);
  });

  it.each([
    [422, 'Esse comando não existe.'],
    [503, 'Não deu certo. Tenta de novo.'],
  ])('keeps the item and explains a %i', async (status, words) => {
    pending([unsure], status);

    await click(`Aprovar: ${unsure.text}`);

    expect(await screen.findByText(words)).toBeTruthy();
    expect(screen.getAllByRole('listitem')).toHaveLength(1);
  });

  it.each([
    [401, 'Só para o dono'],
    [503, 'O painel não respondeu'],
  ])('answers %i with "%s"', async (status, words) => {
    server.use(
      http.get('*/v1/curation/items', () => new HttpResponse(null, { status })),
      http.get('*/v1/ops/platforms', () => new HttpResponse(null, { status: 401 })),
    );

    open('/ops/curation');

    expect(await screen.findByText(words)).toBeTruthy();
  });
});
