from bot.domain.exceptions import GatewayTimeoutError
from bot.ports.platform.whatsapp_port import WhatsAppPort


async def groups(whatsapp: WhatsAppPort, known: list[str]) -> dict[str, str]:
    found = {group['id']: group['subject'] for group in await whatsapp.lookups.group_list()}
    if known and not found:
        # More likely a session still syncing than a bot thrown out of every group at once.
        method = 'group_list'
        raise GatewayTimeoutError(method)
    return found
