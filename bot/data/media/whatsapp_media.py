# The largest media WhatsApp takes. A sticker isn't here, since the gateway edits its bytes (#437).
MIB = 1024 * 1024
WHATSAPP_VIDEO_MAX_BYTES = 100 * MIB
WHATSAPP_MEDIA_LIMITS: frozendict[str, int] = frozendict(
    {
        'video_buffer': WHATSAPP_VIDEO_MAX_BYTES,
        'image_buffer': 16 * MIB,
        'audio_buffer': 16 * MIB,
    }
)
