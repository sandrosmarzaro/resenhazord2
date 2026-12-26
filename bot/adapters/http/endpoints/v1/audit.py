"""Who changed what in the bot's administration."""

from typing import Annotated

from fastapi import APIRouter, Depends

from bot.adapters.http.owner_auth import owner_with
from bot.domain.models.audit_entry import AuditEntry
from bot.domain.models.owner_scope import OwnerScope
from bot.infrastructure.audit_store import SqlAuditStore

router = APIRouter(prefix='/v1/audit', dependencies=[Depends(owner_with(OwnerScope.AUDIT))])


@router.get('')
async def list_entries(store: Annotated[SqlAuditStore, Depends()]) -> list[AuditEntry]:
    return await store.latest()
