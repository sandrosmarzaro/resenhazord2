"""The bot-wide switches: a command or the agent off everywhere, and maintenance."""

from http import HTTPStatus
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Request

from bot.adapters.http.owner_auth import owner_from_the_panel, owner_with
from bot.adapters.http.schemas import FlagBody, FlagsResponse, MaintenanceBody
from bot.application.bot_switches import BotSwitches
from bot.application.switchable_commands import SwitchableCommands
from bot.domain.commands.base import Platform
from bot.domain.models.owner_scope import OwnerScope
from bot.domain.models.switches import Flag, Maintenance

router = APIRouter(prefix='/v1', dependencies=[Depends(owner_with(OwnerScope.FLAGS))])

# Only the owner gets here until devs have a session of their own.
ACTOR = 'owner'


def bot_switches(request: Request) -> BotSwitches:
    return request.app.state.switches


def switchable_commands(request: Request) -> SwitchableCommands:
    return request.app.state.switchable_commands


Switches = Annotated[BotSwitches, Depends(bot_switches)]
Commands = Annotated[SwitchableCommands, Depends(switchable_commands)]


@router.get('/flags')
async def list_flags(switches: Switches, commands: Commands) -> FlagsResponse:
    return FlagsResponse(commands=commands.all(), flags=list(switches.current.flags))


@router.put(
    '/flags/{name}',
    status_code=HTTPStatus.NO_CONTENT,
    dependencies=[Depends(owner_from_the_panel)],
)
async def set_flag(name: str, body: FlagBody, switches: Switches, commands: Commands) -> None:
    if not commands.has(name):
        raise HTTPException(HTTPStatus.NOT_FOUND)
    flag = Flag(name, body.enabled, body.platform, body.reason)
    await switches.apply(switches.store.set_flag(ACTOR, flag))


# Any name: a flag may outlive the command it was for.
@router.delete(
    '/flags/{name}',
    status_code=HTTPStatus.NO_CONTENT,
    dependencies=[Depends(owner_from_the_panel)],
)
async def clear_flag(name: str, switches: Switches, platform: Platform = Platform.ALL) -> None:
    if not await switches.apply(switches.store.clear_flag(ACTOR, name, platform)):
        raise HTTPException(HTTPStatus.NOT_FOUND)


@router.get('/maintenance')
async def read_maintenance(switches: Switches) -> Maintenance:
    return switches.current.maintenance


@router.put(
    '/maintenance',
    status_code=HTTPStatus.NO_CONTENT,
    dependencies=[Depends(owner_from_the_panel)],
)
async def set_maintenance(body: MaintenanceBody, switches: Switches) -> None:
    maintenance = Maintenance(body.enabled, body.message)
    await switches.apply(switches.store.set_maintenance(ACTOR, maintenance))
