from bot.domain.models.people.member_session import MemberRole
from bot.domain.shared.jid import normalize_jid, participant_jids
from bot.ports.platform.whatsapp_port import WhatsAppPort


async def group_name(whatsapp: WhatsAppPort, chat: str) -> str | None:
    # Someone's private chat has no name here.
    if not chat.endswith('@g.us'):
        return None
    return (await whatsapp.lookups.group_metadata(chat)).get('subject')


async def standing(whatsapp: WhatsAppPort, chat: str, person: str) -> MemberRole | None:
    entry = await _participant(whatsapp, chat, person)
    if entry is None:
        return None
    return MemberRole.ADMIN if entry.get('admin') else MemberRole.MEMBER


async def other_id(whatsapp: WhatsAppPort, chat: str, person: str) -> str | None:
    """The LID of someone known by the phone number, or the other way around."""
    entry = await _participant(whatsapp, chat, person)
    forms = participant_jids(entry) if entry else []
    return next((form for form in forms if form != normalize_jid(person)), None)


async def _participant(whatsapp: WhatsAppPort, chat: str, person: str) -> dict | None:
    # The session may hold the phone number while the group lists people by LID.
    jid = normalize_jid(person)
    metadata = await whatsapp.lookups.group_metadata(chat)
    return next((one for one in metadata['participants'] if jid in participant_jids(one)), None)
