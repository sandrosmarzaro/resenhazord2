"""What an order on a chat's mention lists answers: the reply's data, or the refusal's text."""

from collections.abc import Awaitable
from typing import Any

import structlog

logger = structlog.get_logger()

MISSING = 'Não existe um grupo com o nome *{}* 😔'
TAKEN = 'Já existe um grupo com o nome *{}* 😔'

type Outcome = dict[str, Any]


class RefusedError(Exception):
    """Raised with the reply for something the chat's lists don't allow."""


async def outcome(answer: Awaitable[Outcome], failed: str) -> Outcome:
    try:
        return {'ok': True, **await answer}
    except RefusedError as refusal:
        return {'ok': False, 'message': str(refusal)}
    except Exception:
        logger.exception('group_mentions_error', reply=failed)
        return {'ok': False, 'message': failed}


async def require(done: Awaitable[bool], refusal: str, answer: Outcome) -> Outcome:
    if not await done:
        raise RefusedError(refusal)
    return answer
