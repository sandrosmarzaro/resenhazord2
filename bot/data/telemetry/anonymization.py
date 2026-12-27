import re

PERSON = '[pessoa]'
_LINK = '[link]'
_EMAIL = '[email]'
_PHONE = '[telefone]'

PLACEHOLDERS: tuple[str, ...] = (PERSON, _LINK, _EMAIL, _PHONE)

# WhatsApp wraps a contact's name, spaces included, in invisible marks. A cut text may have
# lost the closing one.
CONTACT_NAME = re.compile(r'@\u2068[^\u2069]*(?:\u2069|$)')

# In this order: a link may hold an email, and a JID looks like one and holds a phone number.
ANONYMIZERS: tuple[tuple[re.Pattern[str], str], ...] = (
    (re.compile(r'\b\w+://\S+|\bwww\.\S+', re.IGNORECASE), _LINK),
    (
        re.compile(
            r'(?<![\d:.-])\d[\d:.-]*@(?:s\.whatsapp\.net|c\.us|g\.us|lid|broadcast|newsletter)'
        ),
        PERSON,
    ),
    (re.compile(r'(?<![\w.+-])[\w.+-]+@[\w-]+(?:\.[\w-]+)+'), _EMAIL),
    (re.compile(r'(?<![\w.-])(?:[\w-]+\.)+[a-z]{2,}/\S*', re.IGNORECASE), _LINK),
    (
        re.compile(r'(?<![\w.-])(?:[\w-]+\.)+(?:com|net|org|br|gg|io|dev|app|tv)\b', re.IGNORECASE),
        _LINK,
    ),
    # Discord writes <@id>.
    (re.compile(r'<(?:@[!&]?|#)\d+>|@[\w.]+'), PERSON),
    # Eight digits or more, however they are spaced.
    (re.compile(r'\+?\(?\d(?:[\s().\u2010-\u2015-]*\d){7,}'), _PHONE),
)
