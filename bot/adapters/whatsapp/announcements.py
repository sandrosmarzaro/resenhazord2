import time
from collections.abc import Callable
from typing import ClassVar

from bot.domain.exceptions import MediaUnavailableError
from bot.domain.models.chats.announcement import Attachment, AttachmentKind, Notice
from bot.infrastructure.outside.media_links import MediaLinks
from bot.ports.platform.whatsapp_port import WhatsAppPort


class WhatsAppAnnouncements:
    # One link serves the chats of the next minutes, instead of a copy on disk for each.
    LINK_SECONDS: ClassVar[int] = MediaLinks.TTL_SECONDS // 2
    # WhatsApp shows no text under an audio, so it goes in a message of its own.
    _TEXT_SUFFIX: ClassVar[str] = '00'

    def __init__(
        self,
        whatsapp: WhatsAppPort,
        links: MediaLinks | None,
        me: str,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        self._whatsapp = whatsapp
        self._links = links
        self._me = me
        self._clock = clock
        self._link: tuple[Attachment, str, float] | None = None

    async def to_group(self, chat: str, notice: Notice) -> str:
        # The group's data only comes back while WhatsApp is connected.
        await self._whatsapp.group_metadata(chat)
        return await self._send(chat, notice)

    async def to_person(self, chat: str, notice: Notice) -> str:
        await self._ask_if_connected()
        return await self._send(chat, notice)

    async def _send(self, chat: str, notice: Notice) -> str:
        attachment, options = notice.attachment, {'messageId': notice.message_id}
        text = {'text': notice.text}
        if attachment is None:
            await self._whatsapp.send_message(chat, text, options)
            return notice.message_id
        content = {
            attachment.kind.value: {'url': await self._link_to(attachment)},
            'mimetype': attachment.mimetype,
        }
        if attachment.kind is AttachmentKind.AUDIO:
            await self._whatsapp.send_message(chat, content, options)
            second = {'messageId': notice.message_id + self._TEXT_SUFFIX}
            await self._whatsapp.send_message(chat, text, second)
            return notice.message_id
        if attachment.kind is AttachmentKind.DOCUMENT:
            content['fileName'] = attachment.filename
        content['caption'] = notice.text
        await self._whatsapp.send_message(chat, content, options)
        return notice.message_id

    async def retract(self, chat: str, message_id: str) -> None:
        await self._ask_if_connected()
        # Nothing says whether it had an audio. Deleting a message that isn't there does nothing.
        for one in (message_id, message_id + self._TEXT_SUFFIX):
            key = {'remoteJid': chat, 'fromMe': True, 'id': one}
            await self._whatsapp.send_message(chat, {'delete': key})

    async def _ask_if_connected(self) -> None:
        # A send answers nothing, and would wait in the queue while the gateway is away, to
        # leave all at once later. Whether the bot's own number exists, only WhatsApp answers.
        await self._whatsapp.on_whatsapp([self._me])

    async def _link_to(self, attachment: Attachment) -> str:
        if self._links is None:
            message = 'WhatsApp attachments need MEDIA_BASE_URL'
            raise MediaUnavailableError(message)
        now = self._clock()
        if self._link and self._link[0] == attachment and self._link[2] > now:
            return self._link[1]
        url = await self._links.publish(attachment.data)
        self._link = (attachment, url, now + self.LINK_SECONDS)
        return url
