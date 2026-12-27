from bot.data.telemetry.anonymization import ANONYMIZERS, CONTACT_NAME, PERSON
from bot.domain.constants import BOT_MENTION_TAG, MAX_USER_INPUT_LENGTH


def anonymize(text: str) -> str:
    """The text on one line, with whoever it names or links to behind a placeholder."""
    named = CONTACT_NAME.sub(PERSON, text[:MAX_USER_INPUT_LENGTH].replace(BOT_MENTION_TAG, ''))
    # A line break would add a line to the prompt, Postgres refuses a NUL, and an invisible
    # character would split a phone number.
    line = ''.join(filter(str.isprintable, ' '.join(named.split())))
    for pattern, placeholder in ANONYMIZERS:
        line = pattern.sub(placeholder, line)
    # A request that starts with a mention is talking to the bot.
    return line.removeprefix(PERSON).strip()
