import pytest
from cryptography.fernet import Fernet

from bot.infrastructure.announcements.contact_cipher import ContactCipher

KEY = Fernet.generate_key().decode()
HASH_KEY = 'h' * 32
CONTACT = '5511999990000@s.whatsapp.net'


@pytest.fixture
def cipher():
    return ContactCipher(KEY, HASH_KEY)


class TestContact:
    def test_is_read_back_only_with_the_key(self, cipher):
        encrypted = cipher.encrypt(CONTACT)

        assert '5511999990000' not in encrypted
        assert cipher.decrypt(encrypted) == CONTACT
        other = ContactCipher(Fernet.generate_key().decode(), HASH_KEY)
        assert other.decrypt(encrypted) is None

    def test_has_a_fingerprint_that_depends_on_the_key(self, cipher):
        fingerprint = cipher.fingerprint(CONTACT)

        assert fingerprint == ContactCipher(KEY, HASH_KEY).fingerprint(CONTACT)
        assert fingerprint != ContactCipher(KEY, 'i' * 32).fingerprint(CONTACT)
        assert len(fingerprint) == 64


class TestFromKeys:
    def test_needs_both_good_keys(self):
        assert ContactCipher.from_keys(KEY, HASH_KEY)

    @pytest.mark.parametrize(
        ('encryption_key', 'hash_key'),
        [('', HASH_KEY), (KEY, ''), (KEY, 'short'), ('not a key', HASH_KEY)],
        ids=['no encryption key', 'no hash key', 'short hash key', 'not a Fernet key'],
    )
    def test_a_bad_key_leaves_it_off_instead_of_stopping_the_bot(self, encryption_key, hash_key):
        assert ContactCipher.from_keys(encryption_key, hash_key) is None
