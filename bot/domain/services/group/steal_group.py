import structlog

from bot.data.fun.roman_numerals import to_roman
from bot.ports.outside.http_port import HttpPort
from bot.ports.platform.whatsapp_port import WhatsAppPort
from bot.ports.storage.counter_port import CounterPort

logger = structlog.get_logger()


class StealGroupService:
    COLONY_EMOJI = '🐮🎣🍆'
    COLONY_DESCRIPTION = 'Este grupo pertece agora a Resenha 🔒'
    NOTIFICATION_EXPIRATION = 86400
    LOREMFLICKR_URL = 'https://loremflickr.com/900/900/'

    def __init__(
        self,
        http: HttpPort,
        whatsapp: WhatsAppPort,
        colonies: CounterPort,
        *,
        bot_jid: str,
        resenha_jid: str,
    ) -> None:
        self._http = http
        self._whatsapp = whatsapp
        self._colonies = colonies
        self._bot_jid = bot_jid
        self._resenha_jid = resenha_jid

    async def run(self, data: dict) -> None:
        if data.get('action') != 'promote':
            return

        bot_promoted = any(self._is_bot(p) for p in data.get('participants', []))
        if not bot_promoted:
            return

        group_jid = data['id']
        try:
            await self._steal(group_jid)
        except Exception:
            logger.exception('steal_group_error', group_jid=group_jid)

    def _is_bot(self, participant: dict) -> bool:
        return self._phone_number(participant) == self._bot_jid

    @staticmethod
    def _phone_number(participant: dict) -> str:
        # LID-addressed groups key participants by LID and carry the PN alongside.
        return participant.get('phoneNumber') or participant['id']

    async def _steal(self, group_jid: str) -> None:
        metadata = await self._whatsapp.lookups.group_metadata(group_jid)
        participants = metadata.get('participants', [])

        admins = [p for p in participants if p.get('admin') and not self._is_bot(p)]

        owner_pn = metadata.get('ownerPn', '')
        if any(self._phone_number(p) == owner_pn for p in admins):
            return

        admin_jids = [p['id'] for p in admins]
        await self._whatsapp.actions.group_participants_update(group_jid, admin_jids, 'demote')

        # Keyed by group: a redelivered promote event doesn't claim a second colony.
        colony_number = await self._colonies.increment(group_jid)
        roman = to_roman(colony_number)

        subject = metadata.get('subject', '')
        desc = metadata.get('desc', '')

        await self._whatsapp.profile.group_update_subject(
            group_jid, f'Colônia da Resenha {roman} {self.COLONY_EMOJI}'
        )
        await self._whatsapp.actions.send_message(
            self._resenha_jid,
            {'text': f'Colônia obtida!\n\n*{subject}\n*{desc}'},
            {'ephemeralExpiration': self.NOTIFICATION_EXPIRATION},
        )
        await self._whatsapp.profile.group_update_description(group_jid, self.COLONY_DESCRIPTION)

        image_buffer = await self._http.get_buffer(self.LOREMFLICKR_URL)
        await self._whatsapp.profile.update_profile_picture(group_jid, image_buffer)

        logger.debug('group_stolen', group_jid=group_jid, colony=roman)
