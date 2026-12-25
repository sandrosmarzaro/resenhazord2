import type { GroupMetadata } from '@whiskeysockets/baileys';
import type { CachePort } from './CachePort.js';
import { Sentry } from '../infra/Sentry.js';

export default class FallbackGroupMetadataCache implements CachePort<GroupMetadata> {
  // Keys whose last primary write failed: the primary still holds the value before it.
  private readonly stalePrimaryKeys = new Set<string>();

  constructor(
    private readonly primary: CachePort<GroupMetadata>,
    private readonly fallback: CachePort<GroupMetadata>,
  ) {}

  async get(key: string): Promise<GroupMetadata | undefined> {
    if (this.stalePrimaryKeys.has(key)) return this.fallback.get(key);
    try {
      const value = await this.primary.get(key);
      if (value !== undefined) return value;
    } catch (error) {
      Sentry.logger.warn(Sentry.logger.fmt`Primary cache get failed for key ${key}: ${error}`);
    }
    return this.fallback.get(key);
  }

  async set(key: string, value: GroupMetadata): Promise<void> {
    await this.fallback.set(key, value);
    try {
      await this.primary.set(key, value);
      this.stalePrimaryKeys.delete(key);
    } catch (error) {
      this.stalePrimaryKeys.add(key);
      Sentry.logger.warn(Sentry.logger.fmt`Primary cache set failed for key ${key}: ${error}`);
    }
  }
}
