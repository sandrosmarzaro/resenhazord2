"""What Telegram takes as a command's name and description."""

import re

NAME_PATTERN = re.compile(r'[^a-z0-9_]')
NAME_MAX_LENGTH = 32
DESCRIPTION_MAX_LENGTH = 256
# Past it Telegram refuses the whole list.
MAX_COMMANDS = 100
ACK_REACTION = '\U0001f44d'
