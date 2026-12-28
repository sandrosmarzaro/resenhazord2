import { describe, it, expect, vi, afterEach } from 'vitest';
import type { Redis } from '@upstash/redis';
import type { GroupMetadata } from '@whiskeysockets/baileys';
import PersonNames from '../../../src/cache/PersonNames.js';
import logger from '../../../src/infra/Logger.js';

const GROUP = 'group@g.us';

function mapBackedRedis(): Redis {
  const entries = new Map<string, unknown>();
  return {
    mget: vi.fn(async (...keys: string[]) => keys.map((key) => entries.get(key) ?? null)),
    set: vi.fn(async (key: string, value: unknown) => entries.set(key, value)),
  } as unknown as Redis;
}

const message = (pushName: string | null, key = {}) => ({
  key: { remoteJid: GROUP, participant: '1:7@lid', ...key },
  pushName,
});

const group = (...ids: string[]) =>
  ({ id: GROUP, participants: ids.map((id) => ({ id })) }) as unknown as GroupMetadata;

const namesIn = ({ participants }: GroupMetadata) => participants.map(({ notify }) => notify);

describe('PersonNames', () => {
  afterEach(() => {
    vi.useRealTimers();
    vi.restoreAllMocks();
  });

  it('keeps the name for ninety days under both ids of the person', async () => {
    const redis = mapBackedRedis();

    await new PersonNames(redis).learn(message('Ana', { participantAlt: '55@s.whatsapp.net' }));

    expect(vi.mocked(redis.set).mock.calls).toEqual([
      ['person-name:1@lid', { name: 'Ana' }, { ex: 7776000 }],
      ['person-name:55@s.whatsapp.net', { name: 'Ana' }, { ex: 7776000 }],
    ]);
  });

  it('fills in only the names it knows', async () => {
    const names = new PersonNames(mapBackedRedis());
    await names.learn(message('Ana'));

    expect(namesIn(await names.fill(group('1@lid', '2@lid')))).toEqual(['Ana', undefined]);
  });

  it.each([
    ['a private chat', message('Ana', { remoteJid: '55@s.whatsapp.net' })],
    ['its own message', message('Ana', { fromMe: true })],
    ['no name', message(null)],
    ['a name of only marks', message(' *_~ ')],
  ])('learns nothing from %s', async (_what, given) => {
    const redis = mapBackedRedis();

    await new PersonNames(redis).learn(given);

    expect(redis.set).not.toHaveBeenCalled();
  });

  it.each([
    ['*Ana*\n@todos', 'Ana todos'],
    ['\u202eAna\u200b', 'Ana'],
    ['🗿'.repeat(40), '🗿'.repeat(30)],
  ])('takes out what would change the text around the name', async (given, kept) => {
    const names = new PersonNames(mapBackedRedis());

    await names.learn(message(given));

    expect(namesIn(await names.fill(group('1@lid')))).toEqual([kept]);
  });

  it('writes once a day, and again when the name changes', async () => {
    vi.useFakeTimers({ now: new Date('2026-12-27T12:00:00Z') });
    const redis = mapBackedRedis();
    const names = new PersonNames(redis);

    const written = () => vi.mocked(redis.set).mock.calls.map(([, value]) => value);

    for (const name of ['Ana', 'Ana', 'Ana Clara']) await names.learn(message(name));
    expect(written()).toEqual([{ name: 'Ana' }, { name: 'Ana Clara' }]);

    vi.setSystemTime(new Date('2026-12-28T12:00:00Z'));
    await names.learn(message('Ana Clara'));
    expect(written()).toEqual([{ name: 'Ana' }, { name: 'Ana Clara' }, { name: 'Ana Clara' }]);
  });

  it('tries again on the next message after a write that failed', async () => {
    const redis = mapBackedRedis();
    vi.mocked(redis.set).mockRejectedValueOnce(new TypeError('fetch failed'));
    const names = new PersonNames(redis);

    await expect(names.learn(message('Ana'))).rejects.toThrow('fetch failed');
    await names.learn(message('Ana'));

    expect(namesIn(await names.fill(group('1@lid')))).toEqual(['Ana']);
  });

  it('gives the group back as it came when Redis fails', async () => {
    const mget = vi.fn().mockRejectedValue(new TypeError('fetch failed'));
    const warn = vi.spyOn(logger, 'warn');
    const asked = group('1@lid');

    expect(await new PersonNames({ mget } as unknown as Redis).fill(asked)).toBe(asked);
    expect(warn).toHaveBeenCalledWith({ event: 'person_names_failed', error_type: 'TypeError' });
  });

  it('asks nothing about an empty group', async () => {
    const redis = mapBackedRedis();

    await new PersonNames(redis).fill(group());

    expect(redis.mget).not.toHaveBeenCalled();
  });

  it('does nothing without redis', async () => {
    const names = new PersonNames(null);
    await names.learn(message('Ana'));

    expect(namesIn(await names.fill(group('1@lid')))).toEqual([undefined]);
  });
});
