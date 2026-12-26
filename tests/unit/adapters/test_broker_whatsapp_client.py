import base64
import json

import pytest

from bot.adapters.whatsapp.broker_client import BrokerWhatsAppClient
from bot.domain.exceptions import ExternalServiceError, MediaUnavailableError
from tests.fixtures.mock_broker import MockBrokerPort


def _action(broker: MockBrokerPort, index: int = 0) -> dict:
    exchange, routing_key, body = broker.published[index]
    action = json.loads(body)
    assert (exchange, routing_key) == ('resenhazord.commands', f'wa.action.{action["method"]}')
    return action


class TestFireAndForgetWrites:
    @pytest.fixture
    def anyio_backend(self):
        return 'asyncio'

    @pytest.mark.anyio
    async def test_group_participants_update_publishes_action(self):
        broker = MockBrokerPort()
        client = BrokerWhatsAppClient(broker)

        result = await client.group_participants_update('g@g.us', ['u@s'], 'remove')

        assert result == []
        assert _action(broker) == {
            'method': 'group_participants_update',
            'jid': 'g@g.us',
            'participants': ['u@s'],
            'action': 'remove',
        }

    @pytest.mark.anyio
    async def test_send_message_publishes_action(self):
        broker = MockBrokerPort()
        client = BrokerWhatsAppClient(broker)

        result = await client.send_message('g@g.us', {'text': 'oi'})

        assert result == {}
        action = _action(broker)
        assert action['method'] == 'send_message'
        assert action['content'] == {'text': 'oi'}

    @pytest.mark.anyio
    async def test_update_profile_picture_encodes_image(self):
        broker = MockBrokerPort()
        client = BrokerWhatsAppClient(broker)

        await client.update_profile_picture('g@g.us', b'\x01\x02')

        action = _action(broker)
        assert action['method'] == 'update_profile_picture'
        assert action['image'] == base64.b64encode(b'\x01\x02').decode()

    @pytest.mark.anyio
    async def test_presence_update_publishes_action(self):
        broker = MockBrokerPort()
        client = BrokerWhatsAppClient(broker)

        await client.send_presence_update('composing', 'g@g.us')

        assert _action(broker) == {
            'method': 'send_presence_update',
            'type': 'composing',
            'jid': 'g@g.us',
        }


class TestOnWhatsApp:
    @pytest.fixture
    def anyio_backend(self):
        return 'asyncio'

    @pytest.mark.anyio
    async def test_resolves_jids_via_rpc(self):
        broker = MockBrokerPort()
        broker.rpc_response = json.dumps(
            {'results': [{'exists': True, 'jid': '5511@s.whatsapp.net'}]}
        ).encode()
        client = BrokerWhatsAppClient(broker)

        results = await client.on_whatsapp(['5511'])

        assert results == [{'exists': True, 'jid': '5511@s.whatsapp.net'}]
        exchange, routing_key, body = broker.rpc_calls[0]
        assert (exchange, routing_key) == ('resenhazord.commands', 'wa.rpc.on_whatsapp')
        assert json.loads(body) == {'method': 'on_whatsapp', 'jids': ['5511']}

    @pytest.mark.anyio
    async def test_group_metadata_resolves_via_rpc(self):
        broker = MockBrokerPort()
        broker.rpc_response = json.dumps({'id': 'g@g.us', 'subject': 'Resenha'}).encode()
        client = BrokerWhatsAppClient(broker)

        metadata = await client.group_metadata('g@g.us')

        assert metadata == {'id': 'g@g.us', 'subject': 'Resenha'}
        _, _, body = broker.rpc_calls[0]
        assert json.loads(body) == {'method': 'group_metadata', 'jid': 'g@g.us'}

    @pytest.mark.anyio
    async def test_group_leave_is_an_action(self):
        broker = MockBrokerPort()

        await BrokerWhatsAppClient(broker).group_leave('g@g.us')

        [(_, key, body)] = broker.published
        assert key == 'wa.action.group_leave'
        assert json.loads(body) == {'method': 'group_leave', 'jid': 'g@g.us'}

    @pytest.mark.anyio
    async def test_group_list_resolves_via_rpc(self):
        broker = MockBrokerPort()
        groups = [{'id': 'g@g.us', 'subject': 'Resenha'}]
        broker.rpc_response = json.dumps({'groups': groups}).encode()

        assert await BrokerWhatsAppClient(broker).group_list() == groups

        _, _, body = broker.rpc_calls[0]
        assert json.loads(body) == {'method': 'group_list'}

    @pytest.mark.anyio
    async def test_download_media_tells_the_user_the_media_is_unavailable(self):
        client = BrokerWhatsAppClient(MockBrokerPort())

        with pytest.raises(MediaUnavailableError) as error:
            await client.download_media('MSG_1', 'quoted')

        assert error.value.user_message == BrokerWhatsAppClient.MEDIA_UNAVAILABLE_MESSAGE


class TestRpcTimeout:
    @pytest.fixture
    def anyio_backend(self):
        return 'asyncio'

    @pytest.mark.anyio
    async def test_unanswered_rpc_raises_a_retryable_error_naming_the_method(self, mocker):
        broker = MockBrokerPort()
        broker.rpc_never_replies = True
        mocker.patch.object(BrokerWhatsAppClient, 'RPC_TIMEOUT_SECONDS', 0)
        client = BrokerWhatsAppClient(broker)

        with pytest.raises(ExternalServiceError) as error:
            await client.on_whatsapp(['5511'])

        assert str(error.value) == 'wa_rpc on_whatsapp timed out'
