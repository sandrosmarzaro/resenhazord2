from datetime import timedelta
from types import SimpleNamespace

import pytest
from pymongo.monitoring import CommandFailedEvent, CommandSucceededEvent
from redis.observability import get_observability_instance, reset_observability_instance
from sqlalchemy import create_engine, text
from sqlalchemy.exc import OperationalError

from bot.infrastructure.observability import database_timings
from bot.infrastructure.observability.database_timings import (
    MongoTimings,
    time_postgres,
    time_redis,
)

SERVER = ('localhost', 27017)


@pytest.fixture
def duration(mocker):
    return mocker.patch.object(database_timings, '_duration')


def _recorded(duration) -> list[dict]:
    return [call.args[1] for call in duration.record.call_args_list]


class TestPostgres:
    @pytest.fixture
    def engine(self):
        engine = create_engine('sqlite://')
        time_postgres(engine)
        return engine

    def test_tells_the_connection_from_the_statement(self, engine, duration):
        with engine.connect() as connection:
            connection.execute(text('select 1'))

        assert _recorded(duration) == [
            {'db.system': 'postgresql', 'db.operation.name': 'CONNECT'},
            {'db.system': 'postgresql', 'db.operation.name': 'SELECT'},
        ]

    def test_names_the_error_of_a_statement(self, engine, duration):
        with engine.connect() as connection, pytest.raises(OperationalError):
            connection.execute(text('select * from nowhere'))

        assert _recorded(duration)[-1] == {
            'db.system': 'postgresql',
            'db.operation.name': 'SELECT',
            'error.type': 'OperationalError',
        }

    def test_names_the_error_of_a_connection(self, duration):
        engine = create_engine('sqlite:////nowhere/at/all.db')
        time_postgres(engine)

        with pytest.raises(OperationalError):
            engine.connect()

        assert _recorded(duration) == [
            {
                'db.system': 'postgresql',
                'db.operation.name': 'CONNECT',
                'error.type': 'OperationalError',
            }
        ]

    @pytest.mark.parametrize(
        'context',
        [
            {'connection': None, 'statement': 'select 1'},
            {'connection': SimpleNamespace(info={}), 'statement': None},
            {'connection': SimpleNamespace(info={}), 'statement': 'select 1'},
        ],
    )
    def test_ignores_an_error_with_no_statement_running(self, engine, duration, context):
        engine.dialect.dispatch.handle_error(SimpleNamespace(**context))

        duration.record.assert_not_called()


class TestMongo:
    def test_records_the_time_the_server_took(self, duration):
        MongoTimings().succeeded(
            CommandSucceededEvent(timedelta(seconds=2.5), {}, 'find', 1, SERVER, 1)
        )

        duration.record.assert_called_once_with(
            2.5, {'db.system': 'mongodb', 'db.operation.name': 'FIND'}
        )

    @pytest.mark.parametrize(
        ('failure', 'error'),
        [
            ({'codeName': 'Unauthorized'}, 'Unauthorized'),
            ({'errtype': 'NetworkTimeout'}, 'NetworkTimeout'),
            ({}, 'Unknown'),
        ],
    )
    def test_names_the_error(self, duration, failure, error):
        MongoTimings().failed(
            CommandFailedEvent(timedelta(seconds=1), failure, 'find', 1, SERVER, 1)
        )

        assert _recorded(duration)[0]['error.type'] == error


def test_every_redis_client_is_told_to_measure_itself():
    time_redis()

    enabled = get_observability_instance().is_enabled()
    reset_observability_instance()

    assert enabled
