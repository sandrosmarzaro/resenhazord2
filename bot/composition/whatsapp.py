from bot.domain.services.group.steal_group import StealGroupService
from bot.infrastructure.mongo.idempotent_counter import IdempotentCounter
from bot.infrastructure.outside.http_client import HttpClient
from bot.ports.platform.whatsapp_port import WhatsAppPort
from bot.settings import Settings


def steal_group(whatsapp: WhatsAppPort, settings: Settings) -> StealGroupService:
    return StealGroupService(
        HttpClient(),
        whatsapp,
        IdempotentCounter('colonias', 'number'),
        bot_jid=settings.resenhazord2_jid,
        resenha_jid=settings.resenha_jid,
    )
