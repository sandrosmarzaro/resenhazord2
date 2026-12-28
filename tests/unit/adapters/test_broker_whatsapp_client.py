import base64
import json

import pytest

from bot.adapters.whatsapp.broker_client import BrokerLookups, broker_whatsapp
from bot.domain.exceptions import ExternalServiceError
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
        client = broker_whatsapp(broker, broker)

        await client.actions.group_participants_update('g@g.us', ['u@s'], 'remove')

        assert _action(broker) == {
            'method': 'group_participants_update',
            'jid': 'g@g.us',
            'participants': ['u@s'],
            'action': 'remove',
        }

    @pytest.mark.anyio
    async def test_send_message_publishes_action(self):
        broker = MockBrokerPort()
        client = broker_whatsapp(broker, broker)

        await client.actions.send_message('g@g.us', {'text': 'oi'})

        action = _action(broker)
        assert action['method'] == 'send_message'
        assert action['content'] == {'text': 'oi'}

    @pytest.mark.anyio
    async def test_update_profile_picture_encodes_image(self):
        broker = MockBrokerPort()
        client = broker_whatsapp(broker, broker)

        await client.profile.update_profile_picture('g@g.us', b'\x01\x02')

        action = _action(broker)
        assert action['method'] == 'update_profile_picture'
        assert action['image'] == base64.b64encode(b'\x01\x02').decode()

    @pytest.mark.anyio
    @pytest.mark.parametrize('part', ['subject', 'description'])
    async def test_a_change_of_the_group_text_publishes_action(self, part):
        broker = MockBrokerPort()
        profile = broker_whatsapp(broker, broker).profile
        changes = {
            'subject': profile.group_update_subject,
            'description': profile.group_update_description,
        }

        await changes[part]('g@g.us', 'Resenha')

        method = f'group_update_{part}'
        assert _action(broker) == {'method': method, 'jid': 'g@g.us', part: 'Resenha'}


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
        client = broker_whatsapp(broker, broker)

        results = await client.lookups.on_whatsapp(['5511'])

        assert results == [{'exists': True, 'jid': '5511@s.whatsapp.net'}]
        exchange, routing_key, body = broker.rpc_calls[0]
        assert (exchange, routing_key) == ('resenhazord.commands', 'wa.rpc.on_whatsapp')
        assert json.loads(body) == {'method': 'on_whatsapp', 'jids': ['5511']}

    @pytest.mark.anyio
    async def test_group_metadata_resolves_via_rpc(self):
        broker = MockBrokerPort()
        broker.rpc_response = json.dumps({'id': 'g@g.us', 'subject': 'Resenha'}).encode()
        client = broker_whatsapp(broker, broker)

        metadata = await client.lookups.group_metadata('g@g.us')

        assert metadata == {'id': 'g@g.us', 'subject': 'Resenha'}
        _, _, body = broker.rpc_calls[0]
        assert json.loads(body) == {'method': 'group_metadata', 'jid': 'g@g.us'}

    @pytest.mark.anyio
    async def test_group_leave_is_an_action(self):
        broker = MockBrokerPort()

        await broker_whatsapp(broker, broker).actions.group_leave('g@g.us')

        [(_, key, body)] = broker.published
        assert key == 'wa.action.group_leave'
        assert json.loads(body) == {'method': 'group_leave', 'jid': 'g@g.us'}

    @pytest.mark.anyio
    async def test_group_list_resolves_via_rpc(self):
        broker = MockBrokerPort()
        groups = [{'id': 'g@g.us', 'subject': 'Resenha'}]
        broker.rpc_response = json.dumps({'groups': groups}).encode()

        assert await broker_whatsapp(broker, broker).lookups.group_list() == groups

        _, _, body = broker.rpc_calls[0]
        assert json.loads(body) == {'method': 'group_list'}


class TestRpcTimeout:
    @pytest.fixture
    def anyio_backend(self):
        return 'asyncio'

    @pytest.mark.anyio
    async def test_unanswered_rpc_raises_a_retryable_error_naming_the_method(self, mocker):
        broker = MockBrokerPort()
        broker.rpc_never_replies = True
        mocker.patch.object(BrokerLookups, 'TIMEOUT_SECONDS', 0)
        client = broker_whatsapp(broker, broker)

        with pytest.raises(ExternalServiceError) as error:
            await client.lookups.on_whatsapp(['5511'])

        assert str(error.value) == 'wa_rpc on_whatsapp timed out'
