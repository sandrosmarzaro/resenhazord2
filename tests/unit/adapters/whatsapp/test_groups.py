import pytest

from bot.adapters.whatsapp.groups import groups
from bot.domain.exceptions import GatewayTimeoutError


@pytest.mark.anyio
async def test_names_every_group(mock_whatsapp):
    mock_whatsapp.lookups.group_list.return_value = [{'id': '1@g.us', 'subject': 'Resenha'}]

    assert await groups(mock_whatsapp, ['2@g.us']) == {'1@g.us': 'Resenha'}


@pytest.mark.anyio
async def test_an_empty_list_is_no_answer_when_groups_are_known(mock_whatsapp):
    mock_whatsapp.lookups.group_list.return_value = []

    with pytest.raises(GatewayTimeoutError):
        await groups(mock_whatsapp, ['1@g.us'])


@pytest.mark.anyio
async def test_a_new_bot_is_in_no_group(mock_whatsapp):
    mock_whatsapp.lookups.group_list.return_value = []

    assert await groups(mock_whatsapp, []) == {}
