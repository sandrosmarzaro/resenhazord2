import pytest

from bot.settings import Settings


# Never the .env of the repository: it holds the production addresses.
@pytest.fixture
def settings(monkeypatch) -> Settings:
    for name in Settings.model_fields:
        monkeypatch.delenv(name.upper(), raising=False)
    return Settings(_env_file=None)
