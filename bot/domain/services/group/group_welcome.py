from bot.data.bot.welcome_messages import WHATSAPP_WELCOME
from bot.ports.platform.whatsapp_port import WhatsAppPort


class GroupWelcomeService:
    def __init__(self, whatsapp: WhatsAppPort) -> None:
        self._whatsapp = whatsapp

    async def run(self, data: dict) -> None:
        await self._whatsapp.send_message(data['id'], {'text': WHATSAPP_WELCOME})
