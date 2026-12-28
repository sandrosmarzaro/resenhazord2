"""Build the example bank and upsert it to Upstash Vector.

Run once after changing commands or the hand-authored examples. It keeps the ones the
owner approved in the panel:

    uv run task index:examples
"""

import asyncio

from bot.composition.commands import register_all_commands
from bot.infrastructure.agent.curation_store import SqlCurationVerdicts
from bot.infrastructure.database.database import Database
from bot.infrastructure.llm.example_bank import build_example_bank
from bot.infrastructure.llm.upstash_retriever import UpstashExampleRetriever
from bot.settings import Settings


async def index_example_bank(settings: Settings) -> None:
    registry = register_all_commands(settings).registry
    # Read first: indexing deletes whatever is missing from the bank.
    approved = await SqlCurationVerdicts().examples()
    await Database.close()
    bank = build_example_bank(registry, approved=approved)
    retriever = UpstashExampleRetriever.from_credentials(
        settings.upstash_vector_rest_url, settings.upstash_vector_rest_token
    )
    await retriever.index_examples(bank)


if __name__ == '__main__':
    settings = Settings()
    if not settings.upstash_vector_rest_url:
        message = 'UPSTASH_VECTOR_REST_URL is not set; cannot index the example bank'
        raise SystemExit(message)
    if not settings.database_url:
        message = 'DATABASE_URL is not set; indexing would delete the approved examples'
        raise SystemExit(message)
    asyncio.run(index_example_bank(settings))
