from collections.abc import Awaitable, Callable
from functools import partial
from typing import ClassVar

from bot.data.bot.config_replies import DEV_REPLIES, TOGGLED
from bot.domain.models.chats.chat_config import (
    ChatConfig,
    ChatKey,
    ChatPolicy,
    ChatType,
    CommandToggle,
    DevAccess,
)
from bot.domain.models.command.command_data import CommandData
from bot.domain.services.config.togglable_commands import TogglableCommands
from bot.ports.storage.config_store_port import ConfigStorePort

Handler = Callable[[CommandData, str], Awaitable[str]]


class ConfigEditor:
    _HELP: ClassVar[str] = (
        'Use: *,config on|off|reset <comando|nsfw|download|group|random|info>* '
        'ou *,config policy open|curated* ou *,config dev on|off* '
        'ou *,config bloquear|desbloquear @fulano* ou *,config bloqueados*.'
    )
    _INVALID: ClassVar[str] = '❓ Não reconheço *{token}* como comando ou tipo configurável.'
    _UNKNOWN_POLICY: ClassVar[str] = '❓ Política inválida. Use *open* ou *curated*.'
    _DEV_STATES: ClassVar[frozendict[str, bool]] = frozendict({'on': True, 'off': False})
    _UNKNOWN_DEV_STATE: ClassVar[str] = '❓ Use *,config dev on* ou *,config dev off*.'
    _DEV_STATUS: ClassVar[str] = '🛠️ Devs podem configurar o bot aqui'

    def __init__(
        self,
        store: ConfigStorePort,
        commands: TogglableCommands,
    ) -> None:
        self._store = store
        self._commands = commands
        self._verbs: dict[str, Handler] = {
            'on': partial(self._toggle, enabled=True),
            'off': partial(self._toggle, enabled=False),
            'reset': partial(self._toggle, enabled=None),
            'policy': self._set_policy,
            'dev': self._set_dev_admin,
        }

    async def apply(self, data: CommandData, rest: str) -> str:
        tokens = rest.split()
        if not tokens:
            return await self._render(data)
        handler = self._verbs.get(tokens[0].lower())
        if handler is None:
            return self._HELP
        argument = tokens[1] if len(tokens) > 1 else ''
        return await handler(data, argument)

    async def _toggle(self, data: CommandData, token: str, *, enabled: bool | None) -> str:
        targets = self._commands.resolve(token)
        if not targets:
            return self._INVALID.format(token=token)
        for name in targets:
            await self._store.apply(self._key(data), CommandToggle(name, enabled))
        return f'{TOGGLED[enabled]}: {", ".join(targets)}'

    async def _set_policy(self, data: CommandData, token: str) -> str:
        if token.lower() not in ChatPolicy.__members__.values():
            return self._UNKNOWN_POLICY
        policy = ChatPolicy(token.lower())
        await self._store.apply(self._key(data), policy)
        return f'⚙️ Política deste chat: *{policy.value}*'

    async def _set_dev_admin(self, data: CommandData, token: str) -> str:
        enabled = self._DEV_STATES.get(token.lower())
        if enabled is None:
            return self._UNKNOWN_DEV_STATE
        await self._store.apply(self._key(data), DevAccess(enabled))
        return DEV_REPLIES[enabled]

    async def _render(self, data: CommandData) -> str:
        config = await self._store.load(data.platform or '', data.jid)
        return self._format_status(config)

    @staticmethod
    def _key(data: CommandData) -> ChatKey:
        chat_type = ChatType.GROUP if data.is_group else ChatType.PRIVATE
        return ChatKey(platform=data.platform or '', native_id=data.jid, type=chat_type)

    @classmethod
    def _format_status(cls, config: ChatConfig) -> str:
        enabled = sorted(name for name, on in config.overrides.items() if on)
        disabled = sorted(name for name, on in config.overrides.items() if not on)
        lines = [f'*Config deste chat* (política: {config.policy.value})']
        lines.append(f'✅ {", ".join(enabled)}' if enabled else '✅ —')
        lines.append(f'🚫 {", ".join(disabled)}' if disabled else '🚫 —')
        if config.dev_admin:
            lines.append(cls._DEV_STATUS)
        return '\n'.join(lines)
