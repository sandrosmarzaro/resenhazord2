from bot.application.commands.away_notices import AwayNotices
from bot.application.commands.bot_switches import BotSwitches
from bot.data.bot.config_defaults import SCOPE_DEFAULT_ENABLED, TOGGLABLE_SCOPES
from bot.domain.models.chats.chat_config import ChatConfig, ChatPolicy
from bot.domain.models.command.command_data import CommandData
from bot.domain.models.command.config import CommandConfig
from bot.domain.models.people.blocked_member import BlockedMember
from bot.ports.storage.config_store_port import ConfigStorePort


def is_on(chat_config: ChatConfig, config: CommandConfig) -> bool:
    override = chat_config.override_for(config.name)
    if override is not None:
        return override
    if chat_config.policy is ChatPolicy.CURATED:
        return False
    return SCOPE_DEFAULT_ENABLED[config.scope]


class ConfigService:
    def __init__(
        self, store: ConfigStorePort, switches: BotSwitches, notices: AwayNotices | None = None
    ) -> None:
        self.switches = switches
        self.notices = notices or AwayNotices()
        self._store = store

    async def is_enabled(self, data: CommandData, config: CommandConfig) -> bool:
        if config.scope not in TOGGLABLE_SCOPES:
            return True
        chat_config = await self._store.load(data.platform or '', data.jid)
        return is_on(chat_config, config)

    async def is_blocked(self, data: CommandData) -> bool:
        if self.switches.current.ignores(data):
            return True
        if not data.is_group:
            return False
        chat_config = await self._store.load(data.platform or '', data.jid)
        return chat_config.blocks(BlockedMember.of_sender(data))
