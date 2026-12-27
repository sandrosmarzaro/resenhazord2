import structlog

from bot.domain.builders.reply import Reply
from bot.domain.commands.base import Command
from bot.domain.models.command.command_data import CommandData
from bot.domain.models.command.config import Category, CommandConfig, Flag, ParsedCommand, Platform
from bot.domain.models.contents.message import BotMessage
from bot.domain.services.outside.translator import Translator
from bot.domain.shared.transient_errors import is_transient
from bot.ports.outside.http_port import HttpPort

logger = structlog.get_logger()


class MealRecipesCommand(Command):
    MAX_INGREDIENTS = 20

    def __init__(self, http: HttpPort, translator: Translator) -> None:
        super().__init__()
        self._http = http
        self._translator = translator

    @property
    def config(self) -> CommandConfig:
        return CommandConfig(
            name='comida',
            aliases=['food'],
            flags=[Flag.SHOW, Flag.DM],
            category=Category.RANDOM,
            platforms=[Platform.ALL],
        )

    @property
    def menu_description(self) -> str:
        return 'Receba aleatoriamente uma receita e suas instruções.'

    async def execute(self, data: CommandData, parsed: ParsedCommand) -> list[BotMessage]:
        try:
            return await self._fetch_and_build(data)
        except Exception as error:
            if is_transient(error):
                raise
            logger.exception('upstream_failed', upstream='themealdb')
            return [Reply.to(data).text('Ops, não achei essa receita agora! 🍽️')]

    async def _fetch_and_build(self, data: CommandData) -> list[BotMessage]:
        url = 'https://www.themealdb.com/api/json/v1/1/random.php'
        response = await self._http.get(url)
        response.raise_for_status()
        meal = response.json()['meals'][0]

        caption_en = self._build_caption(meal)
        caption_pt = await self._translator.to_pt(caption_en)
        return [Reply.to(data).image(meal['strMealThumb'], caption_pt)]

    @classmethod
    def _build_caption(cls, meal: dict) -> str:
        title = meal.get('strMeal') or ''
        area = meal.get('strArea') or 'Unknown'
        category = meal.get('strCategory') or ''
        tags = meal.get('strTags') or ''
        instructions = meal.get('strInstructions') or ''

        meta = f'🗺️ {area}   🍽️ {category}'
        if tags:
            meta += f'   🏷️ {tags}'

        ingredients = cls._build_ingredients(meal)
        links = cls._build_links(meal)

        parts = [
            f'*{title}*',
            '',
            meta,
            '',
            '🍲 Ingredients:',
            ingredients,
            '',
            '📝 Step by step:',
            instructions,
        ]
        if links:
            parts.append(links)
        return '\n'.join(parts)

    @classmethod
    def _build_ingredients(cls, meal: dict) -> str:
        lines: list[str] = []
        for i in range(1, cls.MAX_INGREDIENTS + 1):
            ingredient = meal.get(f'strIngredient{i}')
            if not ingredient:
                break
            measure = meal.get(f'strMeasure{i}') or ''
            lines.append(f'- {ingredient} | {measure}')
        return '\n'.join(lines)

    @staticmethod
    def _build_links(meal: dict) -> str:
        parts: list[str] = []
        youtube = meal.get('strYoutube')
        source = meal.get('strSource')
        if youtube:
            parts.append(f'🎥 {youtube}')
        if source:
            parts.append(f'🔗 {source}')
        return '\n'.join(parts)
