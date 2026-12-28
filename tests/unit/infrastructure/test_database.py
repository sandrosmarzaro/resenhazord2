from bot.infrastructure.database.database import Database


class TestEngine:
    def test_configures_pool_to_survive_neon_idle_disconnects(self, mocker):
        create_engine = mocker.patch('bot.infrastructure.database.database.create_async_engine')
        mocker.patch('bot.infrastructure.database.database.time_postgres')
        Database.configure('postgresql+asyncpg://localhost/test')

        Database.engine()

        _, kwargs = create_engine.call_args
        assert kwargs['pool_pre_ping'] is True
        assert kwargs['pool_recycle'] == 300
