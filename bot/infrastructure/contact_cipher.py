import hashlib
import hmac
from typing import ClassVar, Self

import structlog
from cryptography.fernet import Fernet, InvalidToken

logger = structlog.get_logger()


class ContactCipher:
    """Hides someone's contact, and still finds it again (ADR 0019)."""

    MIN_HASH_KEY_BYTES: ClassVar[int] = 32

    def __init__(self, encryption_key: str, hash_key: str) -> None:
        self._fernet = Fernet(encryption_key)
        self._hash_key = hash_key.encode()

    @classmethod
    def from_keys(cls, encryption_key: str, hash_key: str) -> Self | None:
        """None without both keys, or with one that is no good."""
        if not encryption_key or not hash_key:
            return None
        if len(hash_key.encode()) < cls.MIN_HASH_KEY_BYTES:
            logger.warning('contact_keys_refused', reason='CONTACT_HASH_KEY is too short')
            return None
        try:
            return cls(encryption_key, hash_key)
        except ValueError:
            logger.warning('contact_keys_refused', reason='CONTACT_ENCRYPTION_KEY is not Fernet')
            return None

    def fingerprint(self, contact: str) -> str:
        return hmac.new(self._hash_key, contact.encode(), hashlib.sha256).hexdigest()

    def encrypt(self, contact: str) -> str:
        return self._fernet.encrypt(contact.encode()).decode()

    def decrypt(self, encrypted: str) -> str | None:
        """None for what another key encrypted."""
        try:
            return self._fernet.decrypt(encrypted).decode()
        except InvalidToken:
            logger.warning('contact_unreadable')
            return None
