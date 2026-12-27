BUFFER_EXTENSIONS: frozendict[str, str] = frozendict(
    {
        'image_buffer': 'png',
        'video_buffer': 'mp4',
    }
)

# A buffered audio's file extension by its mimetype; any other is an mp4.
AUDIO_EXTENSIONS: frozendict[str, str] = frozendict({'audio/mpeg': 'mp3'})

# Permissions the add-to-server link asks for: send messages (bit 11), embed links
# (bit 14), attach files (bit 15) and use application commands (bit 31).
INVITE_PERMISSIONS: int = (1 << 11) | (1 << 14) | (1 << 15) | (1 << 31)
