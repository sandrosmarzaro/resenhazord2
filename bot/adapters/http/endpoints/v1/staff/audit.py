"""Who changed what in the bot's administration."""

from typing import Annotated

from fastapi import APIRouter, Depends

from bot.adapters.http.auth.staff_auth import staff_with
from bot.domain.models.people.audit_entry import AuditEntry
from bot.domain.models.people.owner_scope import OwnerScope
from bot.infrastructure.database.audit_store import SqlAuditStore

router = APIRouter(prefix='/v1/audit', dependencies=[Depends(staff_with(OwnerScope.AUDIT))])


@router.get('')
async def list_entries(store: Annotated[SqlAuditStore, Depends()]) -> list[AuditEntry]:
    return await store.latest()
