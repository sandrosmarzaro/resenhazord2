import asyncio
import json
from pathlib import Path

import aio_pika
import pytest
from redis.asyncio import Redis
from structlog.testing import capture_logs

from bot.adapters.broker.session_event_consumer import SessionEventConsumer
from bot.data.platform.broker_topology import EVENTS_EXCHANGE
from bot.domain.models.chats.link_state import LinkStatus
from bot.infrastructure.broker.broker import RabbitBroker
from bot.infrastructure.platform.whatsapp_link import WhatsAppLink

AT = '2026-12-26T12:00:00.000Z'


@pytest.fixture
async def broker(rabbitmq_url):
    broker = RabbitBroker()
    await broker.connect(rabbitmq_url)
    yield broker
    await broker.close()


@pytest.fixture
async def link(redis_url, rabbitmq_url, broker):
    redis = Redis.from_url(redis_url)
    await redis.flushdb()
    link = WhatsAppLink(redis, rabbitmq_url)
    await SessionEventConsumer(broker.messages, link).start()
    yield link
    await redis.aclose()


@pytest.fixture
def alert_query() -> str:
    rules = json.loads(Path('observability/grafana/alert-rules.json').read_text())
    [alert] = [rule for rule in rules if rule['uid'] == 'rz2-whatsapp-session-lost']
    return alert['data'][0]['model']['expr']


async def _tell(broker: RabbitBroker, event: str, **fields: str) -> None:
    # As the gateway's SessionLink publishes it.
    body = json.dumps({'event': event, 'at': AT, **fields}).encode()
    await broker.messages.publish(EVENTS_EXCHANGE, f'whatsapp.{event}', body)


async def _until(link: WhatsAppLink, status: LinkStatus) -> None:
    async with asyncio.timeout(10):
        while (await link.read()).status is not status:
            pass


class TestRepair:
    @pytest.mark.anyio
    async def test_a_lost_session_is_paired_again(self, broker, link, rabbitmq_url):
        await _tell(broker, 'session_lost')
        await _until(link, LinkStatus.LOST)

        asked = [await link.repair(), await link.repair()]

        assert asked == [True, False]
        async with await aio_pika.connect(rabbitmq_url) as connection:
            channel = await connection.channel()
            repairs = await channel.get_queue('whatsapp_repairs')
            assert await repairs.get(no_ack=True, timeout=5)
            assert await repairs.get(no_ack=True, fail=False) is None

        await _tell(broker, 'pairing_code', code='ABCD1234')
        async with asyncio.timeout(10):
            while (await link.read()).pairing_code != 'ABCD1234':
                pass

        await _tell(broker, 'session_open')
        await _until(link, LinkStatus.OPEN)


class TestEvents:
    @pytest.mark.anyio
    async def test_a_strange_event_does_not_stop_the_next(self, broker, link):
        with capture_logs() as logs:
            await _tell(broker, 'from_the_future')
            await broker.messages.publish(EVENTS_EXCHANGE, 'whatsapp.broken', b'{}')
            await _tell(broker, 'session_open')
            await _until(link, LinkStatus.OPEN)

        assert [log['event'] for log in logs] == ['session_event_error']

    @pytest.mark.anyio
    async def test_logs_the_loss_the_alert_looks_for(self, broker, link, alert_query):
        with capture_logs() as logs:
            await _tell(broker, 'session_lost')
            await _until(link, LinkStatus.LOST)

        [loss] = logs
        assert f'{{service_name="bot"}} |= "{loss["event"]}"' in alert_query
