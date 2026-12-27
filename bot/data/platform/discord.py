BUFFER_EXTENSIONS: frozendict[str, str] = frozendict(
    {
        'image_buffer': 'png',
        'video_buffer': 'mp4',
    }
)

# A buffered audio's file extension by its mimetype; any other is an mp4.
AUDIO_EXTENSIONS: frozendict[str, str] = frozendict({'audio/mpeg': 'mp3'})

# Past it Discord refuses the command, and the bot would not start.
MAX_COMMANDS = 100

# Send messages, embed links, attach files and use application commands.
INVITE_PERMISSIONS: int = (1 << 11) | (1 << 14) | (1 << 15) | (1 << 31)
