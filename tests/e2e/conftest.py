from collections.abc import Iterator
from urllib.parse import urlsplit

import pytest
from testcontainers.mongodb import MongoDbContainer
from testcontainers.postgres import PostgresContainer
from testcontainers.rabbitmq import RabbitMqContainer
from testcontainers.redis import RedisContainer

from tests.e2e.gateway import Gateway, Group
from tests.e2e.stack import bot_process, build_panel, free_port, pages_server

JWT_SECRET = 'e2e-only-secret-of-at-least-32-bytes'


@pytest.fixture(scope='session')
def browser_type_launch_args(browser_type_launch_args):
    # The Chrome already on the machine and on the CI runners, so there is no download.
    return {'channel': 'chrome', **browser_type_launch_args}


@pytest.fixture(scope='session')
def base_url() -> str:
    return f'http://localhost:{free_port()}'


@pytest.fixture(scope='session')
def redis() -> Iterator[RedisContainer]:
    with RedisContainer('redis:7-alpine') as container:
        yield container


@pytest.fixture(scope='session')
def gateway(base_url, redis, tmp_path_factory) -> Iterator[Gateway]:
    workdir = tmp_path_factory.mktemp('e2e')
    api_port = free_port()
    api_origin = f'http://localhost:{api_port}'
    build_panel(workdir / 'panel', api_origin)
    with (
        RabbitMqContainer('rabbitmq:3.13') as rabbitmq,
        PostgresContainer('postgres:17-alpine', driver='asyncpg') as postgres,
        MongoDbContainer('mongo:7') as mongo,
    ):
        broker = rabbitmq.get_connection_params()
        broker_url = f'amqp://{rabbitmq.username}:{rabbitmq.password}@{broker.host}:{broker.port}/'
        settings = {
            'RABBITMQ_URL': broker_url,
            'REDIS_URL': f'redis://{redis.get_container_host_ip()}:{redis.get_exposed_port(redis.port)}',
            'MONGODB_URI': mongo.get_connection_url(),
            'DATABASE_URL': postgres.get_connection_url(),
            'WEB_ORIGIN': base_url,
            'JWT_SECRET': JWT_SECRET,
            'OWNER_EMAILS': 'owner@panel.test',
            'CF_ACCESS_TEAM_DOMAIN': 'access.test',
            'CF_ACCESS_AUD': 'e2e',
            # Cloudflare's keys for tests. They let everyone in.
            'TURNSTILE_SITE_KEY': '1x00000000000000000000AA',
            'TURNSTILE_SECRET': '1x0000000000000000000000000000000AA',
        }
        with (
            bot_process(workdir, api_port, settings),
            pages_server(workdir / 'panel', urlsplit(base_url).port, api_origin),
        ):
            gateway = Gateway(broker_url)
            yield gateway
            gateway.close()


@pytest.fixture
def group(gateway, redis) -> Group:
    # Every test comes from the same address, so none may count against another's limits.
    redis.exec('redis-cli FLUSHALL')
    group = Group(gateway)
    group.promote()
    return group
