import random
import re

from bot.data.faith.torah_books import TORAH_BOOKS, TORAH_BOOKS_IN_PORTUGUESE
from bot.domain.builders.reply import Reply
from bot.domain.commands.base import Command
from bot.domain.models.command.command_data import CommandData
from bot.domain.models.command.config import (
    ArgType,
    Category,
    CommandConfig,
    Flag,
    OptionDef,
    ParsedCommand,
    Platform,
)
from bot.domain.models.contents.message import BotMessage
from bot.domain.services.outside.translator import Translator
from bot.domain.shared.text import strip_accents
from bot.ports.outside.http_port import HttpPort


class TorahCommand(Command):
    NOT_FOUND_MESSAGE = (
        'Versículo não encontrado. 😔\n\n'
        '📚 *Livros da Torá* 📚\n'
        '- Gênesis (בראשית) — 50 capítulos\n'
        '- Êxodo (שמות) — 40 capítulos\n'
        '- Levítico (ויקרא) — 27 capítulos\n'
        '- Números (במדבר) — 36 capítulos\n'
        '- Deuteronômio (דברים) — 34 capítulos'
    )

    def __init__(self, http: HttpPort, translator: Translator) -> None:
        super().__init__()
        self._http = http
        self._translator = translator

    @property
    def config(self) -> CommandConfig:
        return CommandConfig(
            name='torá',
            aliases=['torah'],
            options=[OptionDef(name='lang', values=['he', 'en', 'pt'])],
            args=ArgType.OPTIONAL,
            args_label='livro capítulo:versículo',
            flags=[Flag.DM, Flag.SHOW],
            category=Category.RANDOM,
            platforms=[Platform.ALL],
        )

    @property
    def menu_description(self) -> str:
        return 'Receba um versículo aleatório da Torá em hebraico e português.'

    async def execute(self, data: CommandData, parsed: ParsedCommand) -> list[BotMessage]:
        rest = parsed.rest.strip()
        lang = parsed.options.get('lang')
        ref = self._parse_ref(rest)

        if ref is None:
            return [Reply.to(data).text(self.NOT_FOUND_MESSAGE)]

        url = f'https://www.sefaria.org/api/texts/{ref}?context=0'
        response = await self._http.get(url)
        response.raise_for_status()
        payload = response.json()

        if payload.get('error'):
            return [Reply.to(data).text(self.NOT_FOUND_MESSAGE)]

        he_raw = payload.get('he', '')
        en_raw = payload.get('text', '')
        if isinstance(he_raw, list):
            he_raw = ' '.join(he_raw)
        if isinstance(en_raw, list):
            en_raw = ' '.join(en_raw)

        if not he_raw and not en_raw:
            return [Reply.to(data).text(self.NOT_FOUND_MESSAGE)]

        return [await self._build_reply(data, payload, lang, he_raw, en_raw)]

    def _parse_ref(self, rest: str) -> str | None:
        if not rest:
            return self._random_ref()
        match = re.fullmatch(r'(.+?)\s+(\d+):(\d+)', rest)
        if not match:
            return None
        book_name, chapter, verse = match.group(1), match.group(2), match.group(3)
        name = TORAH_BOOKS_IN_PORTUGUESE.get(strip_accents(book_name.casefold()), book_name)
        return f'{name}.{chapter}.{verse}'

    @staticmethod
    def _random_ref() -> str:
        book = random.choice(TORAH_BOOKS)
        chapter_idx = random.randrange(len(book['chapters']))
        verse = random.randint(1, int(book['chapters'][chapter_idx]))
        return f'{book["name"]}.{chapter_idx + 1}.{verse}'

    async def _build_reply(
        self,
        data: CommandData,
        payload: dict,
        lang: str | None,
        he_raw: str,
        en_raw: str,
    ) -> BotMessage:
        header = f'*{payload["ref"]} — {payload["heTitle"]}*'
        he = re.sub(r'<[^>]*>', '', he_raw).strip()
        en = re.sub(r'<[^>]*>', '', en_raw).strip()
        if lang == 'he':
            body = f'> {he}'
        elif lang == 'en':
            body = f'> {en}'
        elif lang == 'pt':
            pt = await self._translator.to_pt(en)
            body = f'> {pt}'
        else:
            pt = await self._translator.to_pt(en)
            body = f'> {he}\n\n> {pt}'
        return Reply.to(data).text(f'{header}\n\n{body}')
