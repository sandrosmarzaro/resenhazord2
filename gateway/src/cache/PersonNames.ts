import type { Redis } from '@upstash/redis';
import { jidNormalizedUser, type GroupMetadata, type WAMessage } from '@whiskeysockets/baileys';
import logger from '../infra/Logger.js';

interface StoredName {
  name: string;
}

// WhatsApp gives a name only next to a message, so who writes in a group has theirs kept.
export default class PersonNames {
  private static readonly TTL_SECONDS = 90 * 24 * 60 * 60;
  private static readonly MAX_LENGTH = 30;
  // Marks, a fake mention and invisible characters would change the text around the name.
  private static readonly UNSAFE = /[\s\p{C}*_~`@]+/gu;
  // What this process saved today, so a chatty person costs one write a day.
  private readonly saved = new Map<string, string>();
  private savedOn = '';

  constructor(private readonly redis: Redis | null) {}

  async learn({ key, pushName }: WAMessage): Promise<void> {
    if (key.fromMe || !key.remoteJid?.endsWith('@g.us')) return;
    const name = PersonNames.clean(pushName ?? '');
    if (!name) return;
    this.forgetYesterday();
    await Promise.all(PersonNames.ids(key).map((id) => this.save(id, name)));
  }

  async fill(group: GroupMetadata): Promise<GroupMetadata> {
    if (!this.redis || !group.participants.length) return group;
    try {
      const keys = group.participants.map(({ id }) => PersonNames.key(jidNormalizedUser(id)));
      const found = await this.redis.mget<(StoredName | null)[]>(...keys);
      const participants = group.participants.map((person, index) => ({
        ...person,
        notify: found[index]?.name,
      }));
      return { ...group, participants };
    } catch (error) {
      // The members are still an answer without their names.
      logger.warn({ event: 'person_names_failed', error_type: (error as Error).name });
      return group;
    }
  }

  private async save(id: string, name: string): Promise<void> {
    if (!this.redis || this.saved.get(id) === name) return;
    await this.redis.set(PersonNames.key(id), { name }, { ex: PersonNames.TTL_SECONDS });
    // Only now, so a write that failed is tried again on the next message.
    this.saved.set(id, name);
  }

  private forgetYesterday(): void {
    const today = new Date().toISOString().slice(0, 10);
    if (today !== this.savedOn) this.saved.clear();
    this.savedOn = today;
  }

  private static ids({ participant, participantAlt }: WAMessage['key']): string[] {
    return [participant, participantAlt].flatMap((id) => (id ? [jidNormalizedUser(id)] : []));
  }

  private static clean(name: string): string {
    const plain = name.replace(PersonNames.UNSAFE, ' ').trim();
    return [...plain].slice(0, PersonNames.MAX_LENGTH).join('');
  }

  private static key(id: string): string {
    return `person-name:${id}`;
  }
}
