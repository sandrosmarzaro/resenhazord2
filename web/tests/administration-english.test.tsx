import { screen, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { http, HttpResponse, type JsonBodyType } from 'msw';
import type { components } from '../src/api/schema.js';
import { open } from './open.js';
import { server } from './server.js';

type Schemas = components['schemas'];

const AT = '2026-12-26T12:00:00Z';

const announcement = (changes: Partial<Schemas['Announcement']> = {}) => ({
  id: 'a1',
  text: 'Back at 10 PM.',
  platforms: ['whatsapp', 'discord'],
  status: 'draft',
  stop_reason: null,
  created_at: AT,
  attachment: 'cat.png',
  deliveries: {},
  ...changes,
});

const chat = {
  id: 'c1',
  platform: 'discord',
  name: 'Ball',
  last_seen_on: '2026-12-25',
  uses: 1234,
};

const BOT: Record<string, JsonBodyType> = {
  'ops/platforms': [
    { name: 'whatsapp', status: 'up' },
    { name: 'discord', status: 'failed' },
  ],
  'ops/whatsapp': { status: 'open', since: AT, pairing_code: null },
  'staff/me': {
    actor: 'owner',
    scopes: ['ops', 'flags', 'blocks', 'chats', 'announcements', 'health', 'curation', 'audit'],
  },
  flags: {
    commands: [{ name: 'agent' }, { name: 'placar' }],
    flags: [{ name: 'placar', enabled: false, platform: 'discord', reason: 'ESPN is down.' }],
  },
  maintenance: { enabled: false, message: '' },
  blocks: [
    {
      block: { id: 'b1', platform: 'whatsapp', kind: 'person', native_id: '5511@s.whatsapp.net' },
      name: null,
    },
    { block: { id: 'b2', platform: 'telegram', kind: 'group', native_id: '-3' }, name: null },
  ],
  'blocks/groups': [{ platform: 'telegram', id: '-4', name: '' }],
  devs: [{ id: 'discord:42', platform: 'discord' }],
  chats: [
    chat,
    { ...chat, id: 'c2', platform: 'telegram', name: '', uses: 1 },
    { ...chat, id: 'c3', last_seen_on: null },
  ],
  announcements: [
    announcement(),
    announcement({ id: 'a2', status: 'scheduled', scheduled_for: '2026-12-31T15:00:00Z' }),
    announcement({
      id: 'a3',
      status: 'stopped',
      stop_reason: 'failures',
      deliveries: { sent: 1, failed: 2, unknown: 3, skipped: 4, retracted: 5, kept: 6, waiting: 7 },
    }),
    announcement({ id: 'a4', status: 'sending' }),
  ],
  'announcements/reach': { whatsapp: 1, discord: 2, telegram: null },
  'health/commands': [{ name: 'placar', runs: 1200, failures: 300, common_error: 'TimeoutError' }],
  'ops/dlq': [
    { id: 'one', chat: '1@g.us', chat_name: null, sender: 'Ana', text: ',dl x', failed_at: AT },
    { id: 'two', chat: '2@lid', chat_name: null, sender: null, text: '', failed_at: null },
  ],
  'curation/items': [
    {
      id: 'i1',
      source: 'denied',
      text: 'who won?',
      command: ',placar',
      confidence: 0.42,
      day: '2026-12-26',
    },
  ],
};

function bot(changes: Record<string, JsonBodyType> = {}) {
  const answers = Object.entries({ ...BOT, ...changes });
  server.use(
    ...answers.map(([path, body]) => http.get(`*/v1/${path}`, () => HttpResponse.json(body))),
  );
}

const history = (...changes: Partial<Schemas['Change']>[]) =>
  bot({
    audit: changes.map((change, minute) => ({
      change: { actor: 'owner', target: 'placar:all', before: null, after: null, ...change },
      at: `2026-12-26T12:0${minute}:00Z`,
    })),
  });

const click = async (name: string) => userEvent.click(await screen.findByRole('button', { name }));
const rows = async (name: string) =>
  within(await screen.findByRole('list', { name }))
    .getAllByRole('listitem')
    .map((row) => row.textContent);

beforeEach(() => localStorage.setItem('language', 'en'));
afterEach(() => localStorage.clear());

describe('the administration in English', () => {
  it('keeps its address when the language changes', async () => {
    localStorage.setItem('language', 'pt');
    bot();
    open('/ops');

    await userEvent.click(await screen.findByRole('button', { name: 'PT, idioma: português' }));
    await userEvent.click(screen.getByRole('button', { name: /English/ }));

    expect(await screen.findByRole('heading', { name: 'Platforms' })).toBeTruthy();
    expect(screen.getByText('up')).toBeTruthy();
    expect(screen.getByText('WhatsApp is connected')).toBeTruthy();
    expect(screen.getByText(/^Since 12\/26\/26/)).toBeTruthy();
    expect(window.location.pathname).toBe('/ops');
  });

  it.each([
    ['/ops', 'Platforms'],
    ['/ops/flags', 'On and off'],
    ['/ops/people', 'Blocks and devs'],
    ['/ops/chats', 'Where the bot is'],
    ['/ops/announcements', 'Announce to the groups'],
    ['/ops/health', 'Which commands break'],
    ['/ops/dlq', 'Commands that failed'],
    ['/ops/curation', 'What to teach the bot'],
    ['/ops/audit', 'Who changed what'],
  ])('has nothing left in Portuguese on %s', async (address, title) => {
    history({ action: 'flag.clear' });
    open(address);

    await screen.findByRole('heading', { name: title, level: 1 });
    const said = [...document.querySelectorAll('main *')].flatMap((element) =>
      ['aria-label', 'placeholder'].map((name) => element.getAttribute(name) ?? ''),
    );
    const words = `${document.querySelector('main')!.textContent} ${said.join(' ')}`;
    expect(words).not.toMatch(/[ãõçáéíóúâêô]|\b(de|da|um|uma|para|bloquear|ligar|grupo)\b/i);
  });

  it('sends anyone without a session through Cloudflare', async () => {
    server.use(http.get('*/v1/ops/platforms', () => new HttpResponse(null, { status: 401 })));
    open('/ops');

    expect(await screen.findByRole('heading', { name: 'Only for the owner' })).toBeTruthy();
    expect(screen.getByRole('link', { name: 'Sign in with Cloudflare' })).toBeTruthy();
  });
});

describe('each screen in English', () => {
  it('calls a command by its English name', async () => {
    bot();
    open('/ops/flags');

    expect(await rows('Off now')).toEqual([',scoreOnly on Discord. ESPN is down.Turn on']);
    expect(screen.getByRole('option', { name: 'The AI' })).toBeTruthy();
  });

  it('names who is blocked', async () => {
    bot();
    open('/ops/people');

    const [person, group] = await rows('Blocked');
    expect(person).toContain('Only by the number');
    expect(group).toContain('Group -3');
    expect(screen.getByRole('button', { name: 'Remove 42 from the devs' })).toBeTruthy();
    await click('Pick a group');
    expect(await screen.findByRole('option', { name: 'No name, -4 (Telegram)' })).toBeTruthy();
  });

  it('counts the use of each group, and asks before leaving', async () => {
    bot();
    open('/ops/chats');

    const [server, unnamed, unused] = await rows('Groups');
    expect(server).toContain('1,234 commands in 30 days. The last on 12/25/26');
    expect(unnamed).toContain('Group without a nameTelegram. 1 command in 30 days.');
    expect(unused).toContain('No commands yet');
    await userEvent.click(screen.getAllByRole('button', { name: 'Take the bot out of Ball' })[0]!);
    expect(screen.getByRole('alertdialog').textContent).toContain('leave the whole server of Ball');
    await click('Cancel');
    await click('Take the bot out of Group without a name');
    expect(screen.getByRole('alertdialog').textContent).toContain('The bot will leave Group');
  });

  it('counts a single group, and says which platform did not answer', async () => {
    bot({ chats: [chat] });
    server.use(http.post('*/v1/chats/import', () => HttpResponse.json({ failed: ['telegram'] })));
    open('/ops/chats');
    expect(await screen.findByText('1 group')).toBeTruthy();

    await click('Update now');

    expect(await screen.findByText('No answer from: Telegram.')).toBeTruthy();
  });

  it('tells how an announcement went', async () => {
    bot();
    open('/ops/announcements');

    const [draft, scheduled, stopped] = await rows('Announcements');
    expect(draft).toContain('Attachment: cat.pngDraft. WhatsApp, Discord.');
    expect(scheduled).toMatch(/Goes out on 12\/31\/26/);
    expect(stopped).toMatch(/Written on 12\/26\/26.*five sends in a row failed\. 1 sent, 2 failed/);
    expect(stopped).toContain(
      '3 that may not have arrived, 4 skipped, 5 deleted, 6 that can not be deleted, 7 in the queue.',
    );
    expect(screen.getByText('3 chats get it')).toBeTruthy();
    expect(screen.getByLabelText('Discord (2 chats)')).toBeTruthy();
    expect(screen.getByLabelText('Telegram (no answer)')).toBeTruthy();
  });

  it('asks before sending an announcement', async () => {
    bot();
    open('/ops/announcements');

    await click('Send to everyone');

    const asked = await screen.findByRole('alertdialog', { name: 'Send to everyone' });
    expect(asked.textContent).toContain('It goes to 3 chats on WhatsApp, Discord.');
    await click('Cancel');
    await click('Edit');
    expect(await screen.findByRole('button', { name: 'Take off cat.png' })).toBeTruthy();
  });

  it('counts what breaks', async () => {
    bot();
    open('/ops/health');

    expect(await rows('Commands with failures')).toEqual([
      ',scoreThe most common error is TimeoutError.300 of 1,200 (25%)',
    ]);
    expect(screen.getByText(/^1,200 runs in the period/)).toBeTruthy();
  });

  it('says what will happen to the failed commands', async () => {
    bot();
    open('/ops/dlq');

    const [group, someone] = await rows('Commands that failed');
    expect(group).toMatch(/Group without a name, by Ana1@g\.us12\/26\/26/);
    expect(someone).toContain('No textChat with someone without a name2@lidNo date recorded');
    await click('Resend all');
    await userEvent.selectOptions(screen.getByLabelText('What to do with No text'), 'Delete');
    expect(screen.getByRole('button', { name: 'Confirm: resend 1 and delete 1' })).toBeTruthy();
    await userEvent.click(screen.getByRole('checkbox', { name: 'Select No text' }));
    expect(screen.getByRole('button', { name: 'Resend selected (1)' })).toBeTruthy();
  });

  it('asks for the right command', async () => {
    bot();
    open('/ops/curation');

    const [item] = await rows('Requests');
    expect(item).toContain('The bot got it wrong, 42% sure, 12/26/2026');
    expect(item).toContain('The person said no to ,placar');
    expect(screen.getByLabelText('Command for: who won?')).toBeTruthy();
  });

  it.each([
    [{ action: 'flag.set', after: { enabled: false } }, 'You turned off ,score (everywhere)'],
    [{ action: 'flag.set', after: { enabled: true } }, 'You turned on ,score (everywhere)'],
    [{ action: 'flag.clear', target: 'agent:discord' }, 'You turned on the AI (only on Discord)'],
    [{ action: 'maintenance.set', after: { enabled: true } }, 'You started the maintenance'],
    [{ action: 'maintenance.set', after: { enabled: false } }, 'You ended the maintenance'],
    [{ action: 'block.add', target: 'whatsapp:person' }, 'You blocked a person on WhatsApp'],
    [{ action: 'block.add', target: 'whatsapp:group' }, 'You blocked a group on WhatsApp'],
    [{ action: 'block.remove', target: 'telegram:group' }, 'You unblocked a group on Telegram'],
    [{ action: 'block.remove', target: 'telegram:person' }, 'You unblocked a person on Telegram'],
    [{ action: 'dev.add', target: 'discord' }, 'You added a dev on Discord'],
    [{ action: 'dev.remove', target: 'discord' }, 'You removed a dev on Discord'],
    [{ action: 'chat.leave', target: 'discord' }, 'You took the bot out of a group on Discord'],
    [{ action: 'announcement.create' }, 'You wrote an announcement'],
    [{ action: 'announcement.edit' }, 'You changed an announcement'],
    [{ action: 'announcement.delete' }, 'You deleted an announcement'],
    [{ action: 'announcement.send', after: { chats: 23 } }, 'sent an announcement to 23 chats'],
    [{ action: 'announcement.schedule', after: { at: AT } }, 'an announcement for 12/26/26'],
    [{ action: 'announcement.unschedule' }, 'You canceled the time of an announcement'],
    [{ action: 'announcement.retract' }, 'You asked to delete an announcement for everyone'],
    [{ action: 'announcement.stop', actor: 'bot' }, 'The bot stopped an announcement'],
    [{ action: 'announcement.resume' }, 'You resumed an announcement'],
    [{ action: 'moon.eat', target: 'someone' }, 'You moon.eat someone'],
  ])('tells what happened: %#', async (change, words) => {
    history(change);
    open('/ops/audit');

    const [told] = await rows('Changes');
    expect(told).toContain(words);
  });
});
