import pytest

from bot.domain.models.chats.chat_config import (
    ChatConfig,
    ChatKey,
    ChatPolicy,
    ChatType,
    CommandToggle,
)
from bot.infrastructure.database.cached_config_store import CachedConfigStore


def group_key() -> ChatKey:
    return ChatKey(platform='whatsapp', native_id='120@g.us', type=ChatType.GROUP)


class TestLoad:
    @pytest.mark.anyio
    async def test_caches_within_ttl(self, mocker):
        store = mocker.AsyncMock()
        config = ChatConfig(policy=ChatPolicy.OPEN)
        store.load.return_value = config
        cached = CachedConfigStore(store)

        first = await cached.load('whatsapp', '120@g.us')
        second = await cached.load('whatsapp', '120@g.us')

        assert first is second
        store.load.assert_awaited_once_with('whatsapp', '120@g.us')

    @pytest.mark.anyio
    async def test_keeps_a_quiet_chat_cached_between_commands(self, mocker):
        store = mocker.AsyncMock()
        store.load.return_value = ChatConfig()
        mocker.patch(
            'bot.infrastructure.database.cached_config_store.monotonic',
            side_effect=[0.0, 600.0],
        )
        cached = CachedConfigStore(store)

        await cached.load('whatsapp', '120@g.us')
        await cached.load('whatsapp', '120@g.us')

        store.load.assert_awaited_once_with('whatsapp', '120@g.us')

    @pytest.mark.anyio
    async def test_expires_after_ttl(self, mocker):
        store = mocker.AsyncMock()
        store.load.return_value = ChatConfig()
        mocker.patch(
            'bot.infrastructure.database.cached_config_store.monotonic',
            side_effect=[0.0, 3700.0],
        )
        cached = CachedConfigStore(store)

        await cached.load('whatsapp', '120@g.us')
        await cached.load('whatsapp', '120@g.us')

        assert store.load.await_count == 2


class TestApply:
    @pytest.mark.anyio
    async def test_a_change_is_saved_and_read_again(self, mocker):
        store = mocker.AsyncMock()
        store.load.return_value = ChatConfig()
        cached = CachedConfigStore(store)
        change = CommandToggle('oi', enabled=False)

        await cached.load('whatsapp', '120@g.us')
        await cached.apply(group_key(), change)
        await cached.load('whatsapp', '120@g.us')

        assert store.load.await_count == 2
        store.apply.assert_awaited_once_with(group_key(), change)
