import random

import structlog

from bot.data.games.league_of_legends import (
    LOL_ROLE_EMOJIS,
    LOL_SPELL_EMOJIS,
    LOL_VALID_SPELLS,
)
from bot.domain.builders.reply import Reply
from bot.domain.commands.base import Command
from bot.domain.models.command.command_data import CommandData
from bot.domain.models.command.config import Category, CommandConfig, Flag, ParsedCommand, Platform
from bot.domain.models.contents.message import BotMessage
from bot.domain.services.game.opgg_build import OpggBuild
from bot.domain.shared.transient_errors import is_transient
from bot.ports.outside.http_port import HttpPort

logger = structlog.get_logger()


class LeagueOfLegendsCommand(Command):
    VERSIONS_URL = 'https://ddragon.leagueoflegends.com/api/versions.json'
    CHAMPIONS_URL = 'https://ddragon.leagueoflegends.com/cdn/{version}/data/pt_BR/champion.json'
    SPELLS_URL = 'https://ddragon.leagueoflegends.com/cdn/{version}/data/pt_BR/summoner.json'
    SPLASH_URL = 'https://ddragon.leagueoflegends.com/cdn/img/champion/splash/{champion_id}_0.jpg'

    def __init__(self, http: HttpPort, build: OpggBuild) -> None:
        super().__init__()
        self._http = http
        self._build = build

    @property
    def config(self) -> CommandConfig:
        return CommandConfig(
            name='lol',
            flags=[Flag.SHOW, Flag.DM, 'build'],
            category=Category.RANDOM,
            platforms=[Platform.ALL],
        )

    @property
    def menu_description(self) -> str:
        return 'Receba um campeão aleatório de League of Legends.'

    async def execute(self, data: CommandData, parsed: ParsedCommand) -> list[BotMessage]:
        try:
            version_resp = await self._http.get(self.VERSIONS_URL)
            version_resp.raise_for_status()
            version = version_resp.json()[0]

            champs_resp = await self._http.get(self.CHAMPIONS_URL.format(version=version))
            champs_resp.raise_for_status()
            champions = champs_resp.json()['data']

            champion = random.choice(list(champions.values()))
            splash_url = self.SPLASH_URL.format(champion_id=champion['id'])

            roles_line = '  '.join(
                f'{LOL_ROLE_EMOJIS.get(tag, "❓")} {tag}' for tag in champion['tags']
            )
            info = champion['info']
            lines = [
                f'*{champion["name"]}*',
                f'_{champion["title"]}_',
                '',
                roles_line,
                '',
                f'⚔️ {info["attack"]}/10   🛡️ {info["defense"]}/10',
                f'🔮 {info["magic"]}/10   🎯 {info["difficulty"]}/10',
                '',
            ]

            has_build = 'build' in parsed.flags
            if has_build:
                build_info = await self._build.lines(champion['name'])
                if build_info:
                    lines.extend(build_info)
                    lines.append('')
                else:
                    spells_resp = await self._http.get(self.SPELLS_URL.format(version=version))
                    spells_resp.raise_for_status()
                    spells_data = spells_resp.json()['data']

                    valid_spell_names = [
                        name
                        for name, spell in spells_data.items()
                        if spell['name'] in LOL_VALID_SPELLS
                    ]
                    chosen_spells = random.sample(valid_spell_names, 2)

                    spell_emoji = LOL_SPELL_EMOJIS.get
                    spells_line = '  '.join(
                        f'{spell_emoji(spells_data[key]["name"], "❓")} {spells_data[key]["name"]}'
                        for key in chosen_spells
                    )
                    lines.extend([f'🧙‍♂️ {spells_line}', ''])

            lines.append(f'> {champion["blurb"]}')

            return [Reply.to(data).image(splash_url, '\n'.join(lines))]
        except Exception as error:
            if is_transient(error):
                raise
            logger.exception('upstream_failed', upstream='ddragon')
            return [Reply.to(data).text('Ops, não achei esse campeão agora! 🎮')]
