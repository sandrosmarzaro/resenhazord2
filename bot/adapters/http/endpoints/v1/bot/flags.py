"""The bot-wide switches: a command or the agent off everywhere, and maintenance."""

from http import HTTPStatus
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Request

from bot.adapters.http.auth.owner_auth import owner_from_the_panel
from bot.adapters.http.auth.staff_auth import Staff, staff, staff_with
from bot.adapters.http.schemas.bot import FlagBody, FlagsResponse, MaintenanceBody
from bot.application.commands.bot_switches import BotSwitches
from bot.application.commands.switchable_commands import SwitchableCommands
from bot.domain.models.chats.switches import Flag, Maintenance
from bot.domain.models.command.config import Platform
from bot.domain.models.people.owner_scope import OwnerScope
from bot.infrastructure.database.flag_store import SqlFlagStore

Person = Annotated[Staff, Depends(staff)]

router = APIRouter(prefix='/v1', dependencies=[Depends(staff_with(OwnerScope.FLAGS))])


def bot_switches(request: Request) -> BotSwitches:
    return request.app.state.switches


def switchable_commands(request: Request) -> SwitchableCommands:
    return request.app.state.switchable_commands


Switches = Annotated[BotSwitches, Depends(bot_switches)]
FlagStore = Annotated[SqlFlagStore, Depends()]
Commands = Annotated[SwitchableCommands, Depends(switchable_commands)]


def switchable(name: str, commands: Commands) -> str:
    if not commands.has(name):
        raise HTTPException(HTTPStatus.NOT_FOUND)
    return name


Switchable = Annotated[str, Depends(switchable)]


@router.get('/flags')
async def list_flags(switches: Switches, commands: Commands) -> FlagsResponse:
    return FlagsResponse(commands=commands.all(), flags=list(switches.current.flags))


@router.put(
    '/flags/{name}',
    status_code=HTTPStatus.NO_CONTENT,
    dependencies=[Depends(owner_from_the_panel)],
)
async def set_flag(
    person: Person,
    name: Switchable,
    body: FlagBody,
    switches: Switches,
    flags: FlagStore,
) -> None:
    flag = Flag(name, body.enabled, body.platform, body.reason)
    await switches.apply(flags.set(person.actor, flag))


# Any name: a flag may outlive the command it was for.
@router.delete(
    '/flags/{name}',
    status_code=HTTPStatus.NO_CONTENT,
    dependencies=[Depends(owner_from_the_panel)],
)
async def clear_flag(
    person: Person,
    name: str,
    switches: Switches,
    flags: FlagStore,
    platform: Platform = Platform.ALL,
) -> None:
    if not await switches.apply(flags.clear(person.actor, name, platform)):
        raise HTTPException(HTTPStatus.NOT_FOUND)


@router.get('/maintenance')
async def read_maintenance(switches: Switches) -> Maintenance:
    return switches.current.maintenance


@router.put(
    '/maintenance',
    status_code=HTTPStatus.NO_CONTENT,
    dependencies=[Depends(owner_from_the_panel)],
)
async def set_maintenance(person: Person, body: MaintenanceBody, switches: Switches) -> None:
    maintenance = Maintenance(body.enabled, body.message)
    await switches.apply(switches.store.set_maintenance(person.actor, maintenance))
