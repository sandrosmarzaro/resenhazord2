from time import monotonic

from bot.domain.models.chats.chat_config import ChatConfig, ChatKey, ConfigChange
from bot.ports.storage.config_store_port import ConfigStorePort


class CachedConfigStore:
    # Only for edits made straight in the database, since every write clears its entry.
    _TTL_SECONDS = 3600.0

    def __init__(self, store: ConfigStorePort) -> None:
        self._store = store
        self._cache: dict[tuple[str, str], tuple[float, ChatConfig]] = {}

    async def load(self, platform: str, native_id: str) -> ChatConfig:
        cache_key = (platform, native_id)
        now = monotonic()
        cached = self._cache.get(cache_key)
        if cached is not None and now - cached[0] < self._TTL_SECONDS:
            return cached[1]
        config = await self._store.load(platform, native_id)
        self._cache[cache_key] = (now, config)
        return config

    async def apply(self, key: ChatKey, change: ConfigChange) -> None:
        await self._store.apply(key, change)
        self._cache.pop((key.platform, key.native_id), None)
