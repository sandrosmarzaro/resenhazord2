from bot.adapters.whatsapp.port import WhatsAppPort
from bot.domain.jid import normalize_jid, participant_jids
from bot.domain.models.member_session import MemberRole


async def standing(whatsapp: WhatsAppPort, chat: str, person: str) -> MemberRole | None:
    # The session may hold the phone number while the group lists people by LID.
    jid = normalize_jid(person)
    metadata = await whatsapp.group_metadata(chat)
    entry = next((one for one in metadata['participants'] if jid in participant_jids(one)), None)
    if entry is None:
        return None
    return MemberRole.ADMIN if entry.get('admin') else MemberRole.MEMBER
