import { describe, it, expect, vi } from 'vitest';

import CreateAuthState from '../../../src/auth/CreateAuthState.js';
import MongoDBConnection from '../../../src/infra/MongoDBConnection.js';

describe('CreateAuthState', () => {
  it('erases every stored key of the session', async () => {
    const deleteMany = vi.fn();
    const getCollection = vi
      .spyOn(MongoDBConnection, 'getCollection')
      .mockResolvedValue({ deleteMany } as never);

    await CreateAuthState.clear();

    expect(getCollection).toHaveBeenCalledExactlyOnceWith('auth_state');
    expect(deleteMany).toHaveBeenCalledExactlyOnceWith({});
  });
});
