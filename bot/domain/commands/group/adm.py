import random

import structlog

from bot.data.bot.swearings import SWEARINGS
from bot.domain.builders.reply import Reply
from bot.domain.commands.base import Command
from bot.domain.models.command.command_data import CommandData
from bot.domain.models.command.config import Category, CommandConfig, ParsedCommand
from bot.domain.models.contents.message import BotMessage
from bot.domain.shared.jid import strip_jid

logger = structlog.get_logger()


class AdmCommand(Command):
    @property
    def config(self) -> CommandConfig:
        return CommandConfig(name='adm', group_only=True, category=Category.GROUP)

    @property
    def menu_description(self) -> str:
        return 'Manda uma zoeira aleatória pros administradores do grupo.'

    async def execute(self, data: CommandData, parsed: ParsedCommand) -> list[BotMessage]:
        metadata = await self.whatsapp.lookups.group_metadata(data.jid)
        admins = [p for p in metadata['participants'] if p.get('admin')]
        admin_jids = [a['id'] for a in admins]
        admin_mentions = [f'@{strip_jid(a["id"])} ' for a in admins]
        swearing = random.choice(SWEARINGS)
        logger.info('adm_command', jid=data.jid, admin_count=len(admins))
        text = f'Fala, administração! 😏\nVocê é {swearing}\n{"".join(admin_mentions)}'
        return [Reply.to(data).text(text, admin_jids)]
