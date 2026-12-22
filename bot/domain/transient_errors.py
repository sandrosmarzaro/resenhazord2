from functools import singledispatch
from http import HTTPStatus

import httpx


# A failure worth the broker's delayed retry: the upstream is down or slow, not
# telling us the request is wrong. 4xx and bad payloads stay with the command.
@singledispatch
def is_transient(_error: BaseException) -> bool:
    return False


@is_transient.register
def _(_error: httpx.TimeoutException | httpx.NetworkError) -> bool:
    return True


@is_transient.register
def _(error: httpx.HTTPStatusError) -> bool:
    return error.response.status_code >= HTTPStatus.INTERNAL_SERVER_ERROR


# A task group wraps a parallel download's failure.
@is_transient.register
def _(error: BaseExceptionGroup) -> bool:
    return any(is_transient(inner) for inner in error.exceptions)
