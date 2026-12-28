import re
from collections.abc import Awaitable, Callable

from bot.domain.builders.reply import Reply
from bot.domain.commands.base import Command
from bot.domain.models.chats.removal_targets import RemovalTargets
from bot.domain.models.command.command_data import CommandData
from bot.domain.models.command.config import ArgType, Category, CommandConfig, ParsedCommand
from bot.domain.models.contents.message import BotMessage
from bot.domain.services.group.mention_list_members import MentionListMembers
from bot.domain.services.group.mention_list_owner import MentionListOwner
from bot.domain.services.group.mention_list_reader import MentionListReader
from bot.domain.services.group.mention_nicknames import MentionNicknames
from bot.domain.services.group.mention_outcome import Outcome
from bot.domain.shared.jid import strip_jid

SubHandler = Callable[[CommandData, str], Awaitable[list[BotMessage]]]

_MISSING_NAME = 'Cadê o nome do grupo? 🤔'
_RESERVED = ('add', 'exit', 'create', 'delete', 'rename', 'list', 'alias')
_MAX_NAME_LENGTH = 15


class GroupMentionsCommand(Command):
    MENTION_PATTERN = re.compile(r'\s*@\d+\s*')

    def __init__(
        self,
        reader: MentionListReader,
        owner: MentionListOwner,
        members: MentionListMembers,
        nicknames: MentionNicknames,
    ) -> None:
        super().__init__()
        self._reader = reader
        self._owner = owner
        self._members = members
        self._nicknames = nicknames
        self._handlers: dict[str, SubHandler] = {
            'create': self._handle_create,
            'rename': self._handle_rename,
            'delete': self._handle_delete,
            'list': self._handle_list,
            'add': self._handle_add,
            'exit': self._handle_exit,
            'alias': self._handle_alias,
        }

    @property
    def config(self) -> CommandConfig:
        return CommandConfig(
            name='grupo',
            aliases=['group'],
            args=ArgType.OPTIONAL,
            args_label='subcomando',
            group_only=True,
            category=Category.GROUP,
        )

    @property
    def menu_description(self) -> str:
        return 'Comando complexo. Use *,menu grupo* para detalhes.'

    async def execute(self, data: CommandData, parsed: ParsedCommand) -> list[BotMessage]:
        rest = parsed.rest.strip()
        keyword, _, sub_rest = rest.partition(' ')
        handler = self._handlers.get(keyword.lower())
        if handler:
            return await handler(data, sub_rest.strip())
        return await self._handle_mention(data, rest)

    async def _handle_create(self, data: CommandData, rest: str) -> list[BotMessage]:
        group_name = self.MENTION_PATTERN.sub('', rest).lower()
        if not group_name:
            return [Reply.to(data).text(_MISSING_NAME)]
        if refusal := _refusal(group_name):
            return [Reply.to(data).text(refusal)]

        result = await self._owner.create(
            data.jid, data.sender_jid, group_name, data.mentioned_jids
        )
        return _answer(data, result, 'Grupo *{group_name}* criado com sucesso! 🎉')

    async def _handle_rename(self, data: CommandData, rest: str) -> list[BotMessage]:
        if not re.prefixmatch(r'\S+\s+\S+', rest):
            return [Reply.to(data).text('Cadê os nomes dos grupos? 🤔')]
        parts = rest.split()
        old_name, new_name = parts[0].lower(), parts[1].lower()
        if refusal := _refusal(new_name):
            return [Reply.to(data).text(refusal)]

        name = await self._nicknames.name_of(data.jid, old_name)
        result = await self._owner.rename(data.jid, name, new_name)
        return _answer(
            data, result, 'Grupo *{old_name}* renomeado para *{new_name}* com sucesso! 🎉'
        )

    async def _handle_alias(self, data: CommandData, rest: str) -> list[BotMessage]:
        name, _, nickname = rest.lower().partition(' ')
        nickname = nickname.strip()
        if not nickname:
            return [Reply.to(data).text('Manda assim: *,grupo alias lol league* 🤔')]
        text = _refusal(nickname) or await self._nicknames.give(data.jid, name, nickname)
        return [Reply.to(data).text(text)]

    async def _handle_delete(self, data: CommandData, rest: str) -> list[BotMessage]:
        group_name = rest.lower()
        if not group_name:
            return [Reply.to(data).text(_MISSING_NAME)]
        if name := await self._nicknames.drop(data.jid, group_name):
            return [Reply.to(data).text(f'O grupo *{name}* perdeu o apelido *{group_name}*! 🎉')]
        result = await self._owner.delete(data.jid, group_name)
        return _answer(data, result, 'Grupo *{group_name}* deletado com sucesso! 🎉')

    async def _handle_list(self, data: CommandData, rest: str) -> list[BotMessage]:
        group_name = rest.lower()
        if not group_name:
            result = await self._reader.list_all(data.jid)
            if not result['ok']:
                return [Reply.to(data).text(result['message'])]
            lines = [_line(group) for group in result['groups']]
            return [Reply.to(data).text('📜 *GRUPOS* 📜\n\n' + '\n'.join(lines))]

        name = await self._nicknames.name_of(data.jid, group_name)
        result = await self._reader.list_one(data.jid, name)
        if not result['ok']:
            return [Reply.to(data).text(result['message'])]
        lines = [f'- {i + 1}º @{strip_jid(p)}' for i, p in enumerate(result['participants'])]
        text = f'📜 *{name.upper()}* 📜\n\n' + '\n'.join(lines)
        return [Reply.to(data).text(text, result['participants'])]

    async def _handle_add(self, data: CommandData, rest: str) -> list[BotMessage]:
        group_name = self.MENTION_PATTERN.sub('', rest).lower()
        if not group_name:
            return [Reply.to(data).text(_MISSING_NAME)]

        name = await self._nicknames.name_of(data.jid, group_name)
        result = await self._members.add(data.jid, name, data.sender_jid, data.mentioned_jids)
        who = 'Você foi adicionado' if result.get('self_only') else 'Participantes adicionados'
        return _answer(data, result, who + ' ao grupo *{group_name}* com sucesso! 🎉')

    async def _handle_exit(self, data: CommandData, rest: str) -> list[BotMessage]:
        parts = rest.split()
        group_name = parts[0].lower() if parts else ''
        if not group_name:
            return [Reply.to(data).text(_MISSING_NAME)]
        numbers = [part.rstrip('º') for part in parts[1:]]
        indices = [int(number) for number in numbers if number.isdigit()]
        targets = RemovalTargets(indices=indices, mentioned=data.mentioned_jids)

        name = await self._nicknames.name_of(data.jid, group_name)
        result = await self._members.exit(data.jid, name, data.sender_jid, targets)
        who = 'Você foi removido' if result.get('self_only') else 'Participantes removidos'
        return _answer(data, result, who + ' do grupo *{group_name}* com sucesso! 🎉')

    async def _handle_mention(self, data: CommandData, rest: str) -> list[BotMessage]:
        parts = rest.split(maxsplit=1)
        group_name = parts[0].lower() if parts else ''
        if not group_name:
            return [Reply.to(data).text(_MISSING_NAME)]
        text = parts[1] if len(parts) > 1 else ''

        name = await self._nicknames.name_of(data.jid, group_name)
        result = await self._reader.mention(data.jid, name)
        if not result['ok']:
            return [Reply.to(data).text(result['message'])]

        participants = result['participants']
        mentions = [f'@{strip_jid(p)}' for p in participants]
        prefix = f'{text}\n\n' if text else ''
        return [Reply.to(data).text(f'{prefix}{" ".join(mentions)}', participants)]


def _answer(data: CommandData, result: Outcome, done: str) -> list[BotMessage]:
    text = done.format(**result) if result['ok'] else result['message']
    return [Reply.to(data).text(text)]


def _line(group: Outcome) -> str:
    nicknames = f' ({", ".join(group["nicknames"])})' if group.get('nicknames') else ''
    return f'- _{group["name"]}_{nicknames}'


def _refusal(name: str) -> str | None:
    if len(name) > _MAX_NAME_LENGTH:
        return 'O nome do grupo é desse tamanho! ✋    🤚'
    if any(keyword in name.lower() for keyword in _RESERVED):
        return 'O nome do grupo não pode ser um comando!'
    if re.search(r'\s', name):
        return 'O nome do grupo não pode ter espaço!'
    return None
