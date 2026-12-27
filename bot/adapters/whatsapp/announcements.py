from bot.adapters.whatsapp.port import WhatsAppPort


async def announce(whatsapp: WhatsAppPort, chat: str, text: str, message_id: str) -> str:
    # A send answers nothing, and would wait in the queue while the gateway is away, to leave
    # all at once later. The group's data only comes back while WhatsApp is connected.
    await whatsapp.group_metadata(chat)
    await whatsapp.send_message(chat, {'text': text}, {'messageId': message_id})
    return message_id


async def announce_to_person(
    whatsapp: WhatsAppPort, person: str, text: str, message_id: str
) -> str:
    await whatsapp.send_message(person, {'text': text}, {'messageId': message_id})
    return message_id
