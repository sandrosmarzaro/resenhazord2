from http import HTTPStatus
from pathlib import PurePath

from fastapi import HTTPException, Request
from starlette.datastructures import UploadFile
from starlette.types import Message

from bot.domain.models.chats.announcement import Attachment

# What Discord takes from a bot, the smallest limit of the three.
MAX_ATTACHMENT_BYTES = 10_000_000
MAX_NAME_LENGTH = 100
# The boundaries and headers around the file.
FORM_OVERHEAD_BYTES = 10_000
FILE_FORM = {
    'multipart/form-data': {
        'schema': {
            'type': 'object',
            'required': ['file'],
            'properties': {'file': {'type': 'string', 'format': 'binary'}},
        }
    }
}


async def read_attachment(request: Request) -> Attachment:
    # An UploadFile parameter would be read whole before anyone asks who is sending it.
    async with _capped(request).form(max_files=1, max_fields=0) as form:
        file = form.get('file')
        if not isinstance(file, UploadFile):
            raise HTTPException(HTTPStatus.UNPROCESSABLE_CONTENT)
        name = PurePath(file.filename or 'arquivo').name[-MAX_NAME_LENGTH:]
        mimetype = file.content_type or 'application/octet-stream'
        attachment = Attachment.of(name, mimetype, await file.read())
    if len(attachment.data) > MAX_ATTACHMENT_BYTES:
        raise HTTPException(HTTPStatus.CONTENT_TOO_LARGE)
    return attachment


def _capped(request: Request) -> Request:
    """The same request, refused as soon as it brings more than an attachment."""
    left = MAX_ATTACHMENT_BYTES + FORM_OVERHEAD_BYTES

    async def receive() -> Message:
        nonlocal left
        message = await request.receive()
        left -= len(message.get('body', b''))
        if left < 0:
            raise HTTPException(HTTPStatus.CONTENT_TOO_LARGE)
        return message

    return Request(request.scope, receive)
