"""The people and groups the bot ignores everywhere."""

import asyncio
from http import HTTPStatus
from typing import Annotated
from uuid import UUID, uuid7

from fastapi import APIRouter, Depends, HTTPException, Request

from bot.adapters.http.endpoints.v1.devs import Roster, person_ids
from bot.adapters.http.endpoints.v1.flags import Switches
from bot.adapters.http.owner_auth import owner_from_the_panel
from bot.adapters.http.schemas import BlockBody, ListedBlock, NamedGroup
from bot.adapters.http.staff_auth import Staff, staff, staff_with
from bot.application.people import People
from bot.domain.commands.base import Platform
from bot.domain.models.global_block import BlockKind, GlobalBlock
from bot.domain.models.owner_scope import OwnerScope
from bot.infrastructure.block_store import SqlBlockStore
from bot.infrastructure.known_groups import known_groups

Person = Annotated[Staff, Depends(staff)]

router = APIRouter(prefix='/v1/blocks', dependencies=[Depends(staff_with(OwnerScope.BLOCKS))])

Store = Annotated[SqlBlockStore, Depends()]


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


# Apart from the blocks because naming every group takes the platforms a few seconds.
@router.get('/groups')
async def list_groups(request: Request) -> list[NamedGroup]:
    """The groups that may be blocked: where the bot was used or configured."""
    platforms = [platform for platform in Platform if platform is not Platform.ALL]
    found = await asyncio.gather(*(_groups_of(platform, request) for platform in platforms))
    groups = [group for listed in found for group in listed]
    return sorted(groups, key=lambda group: (not group.name, group.name.casefold()))


async def _groups_of(platform: Platform, request: Request) -> list[NamedGroup]:
    ids = await known_groups(platform)
    names = await request.app.state.group_names.of(platform, ids)
    return [NamedGroup(platform=platform, id=one, name=names.get(one, '')) for one in ids]


async def requested_block(body: BlockBody, request: Request, roster: Roster) -> GlobalBlock:
    ids = await _ids_to_block(body, request.app.state.people)
    if await roster.has_any(ids):
        raise HTTPException(HTTPStatus.CONFLICT)
    return GlobalBlock(uuid7(), body.platform, body.kind, *ids)


async def _ids_to_block(body: BlockBody, people: People) -> list[str]:
    if body.kind is BlockKind.PERSON:
        return await person_ids(people, body.platform, body.id)
    if body.id not in await known_groups(body.platform):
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
