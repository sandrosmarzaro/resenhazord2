from bot.settings import Settings


def _settings(**values: str) -> Settings:
    return Settings(_env_file=None, **values)


class TestMediaByReference:
    def test_turns_on_with_a_base_url_and_a_long_enough_secret(self):
        settings = _settings(media_base_url='http://10.0.0.2:8000', media_url_secret='s' * 32)

        assert settings.media_by_reference is True

    def test_stays_off_with_a_short_secret(self):
        settings = _settings(media_base_url='http://10.0.0.2:8000', media_url_secret='short')

        assert settings.media_by_reference is False

    def test_stays_off_without_a_base_url(self):
        settings = _settings(media_base_url='', media_url_secret='s' * 32)

        assert settings.media_by_reference is False
