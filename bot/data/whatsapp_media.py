# The largest media WhatsApp takes per reply content type, enforced before spooling when
# reply media rides by reference (#437). Only these types go by reference: a sticker's
# bytes are edited on the gateway (exif), so it stays inline.
MIB = 1024 * 1024
WHATSAPP_MEDIA_LIMITS: frozendict[str, int] = frozendict(
    {
        'video_buffer': 100 * MIB,
        'image_buffer': 16 * MIB,
        'audio_buffer': 16 * MIB,
    }
)
