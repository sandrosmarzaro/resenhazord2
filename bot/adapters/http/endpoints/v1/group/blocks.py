"""The people and groups the bot ignores everywhere."""

from http import HTTPStatus
from typing import Annotated
from uuid import UUID, uuid7

from fastapi import APIRouter, Depends, HTTPException, Request

from bot.adapters.http.auth.owner_auth import owner_from_the_panel
from bot.adapters.http.auth.staff_auth import Staff, staff, staff_with
from bot.adapters.http.endpoints.v1.bot.flags import Switches
from bot.adapters.http.endpoints.v1.staff.devs import Roster, person_ids
from bot.adapters.http.schemas.group import BlockBody, ListedBlock, NamedGroup
from bot.application.chats.people import People
from bot.domain.models.command.config import Platform
from bot.domain.models.people.global_block import BlockKind, GlobalBlock
from bot.domain.models.people.owner_scope import OwnerScope
from bot.infrastructure.database.block_store import SqlBlockStore
from bot.infrastructure.database.chat_store import SqlChatStore

Person = Annotated[Staff, Depends(staff)]

router = APIRouter(prefix='/v1/blocks', dependencies=[Depends(staff_with(OwnerScope.BLOCKS))])

Store = Annotated[SqlBlockStore, Depends()]
Chats = Annotated[SqlChatStore, Depends()]


@router.get('')
async def list_blocks(request: Request, switches: Switches) -> list[ListedBlock]:
    blocks = switches.current.blocks
    names: dict[str, str] = {}
    for platform in {block.platform for block in blocks}:
        groups = [
            block.native_id
            for block in blocks
            if block.platform == platform and block.kind is BlockKind.GROUP
        ]
        names |= await request.app.state.group_names.of(platform, groups)
    return [ListedBlock(block=block, name=names.get(block.native_id)) for block in blocks]


@router.get('/groups')
async def list_groups(chats: Chats) -> list[NamedGroup]:
    """The groups that may be blocked: every one the bot is in."""
    groups = [
        NamedGroup(platform=platform, id=native_id, name=name)
        for platform in Platform
        if platform is not Platform.ALL
        for native_id, name in (await chats.names(platform)).items()
    ]
    return sorted(groups, key=lambda group: (not group.name, group.name.casefold()))


async def requested_block(
    body: BlockBody, request: Request, roster: Roster, chats: Chats
) -> GlobalBlock:
    ids = await _ids_to_block(body, request.app.state.people, chats)
    if await roster.has_any(ids):
        raise HTTPException(HTTPStatus.CONFLICT)
    return GlobalBlock(uuid7(), body.platform, body.kind, *ids)


async def _ids_to_block(body: BlockBody, people: People, chats: SqlChatStore) -> list[str]:
    if body.kind is BlockKind.PERSON:
        return await person_ids(people, body.platform, body.id)
    if body.id not in await chats.names(body.platform):
        raise HTTPException(HTTPStatus.NOT_FOUND)
    return [body.id]


@router.post(
    '',
    status_code=HTTPStatus.NO_CONTENT,
    dependencies=[Depends(owner_from_the_panel)],
    responses={
        HTTPStatus.NOT_FOUND: {'description': 'Nobody has this number, or the group is unknown'},
        HTTPStatus.CONFLICT: {'description': 'A dev can not be blocked'},
        HTTPStatus.SERVICE_UNAVAILABLE: {'description': 'WhatsApp did not answer'},
    },
)
async def add_block(
    person: Person,
    block: Annotated[GlobalBlock, Depends(requested_block)],
    switches: Switches,
    store: Store,
) -> None:
    """Blocking someone already blocked changes nothing."""
    await switches.apply(store.add(person.actor, block))


@router.delete(
    '/{block_id}',
    status_code=HTTPStatus.NO_CONTENT,
    dependencies=[Depends(owner_from_the_panel)],
)
async def remove_block(person: Person, block_id: UUID, switches: Switches, store: Store) -> None:
    if not await switches.apply(store.remove(person.actor, block_id)):
        raise HTTPException(HTTPStatus.NOT_FOUND)
