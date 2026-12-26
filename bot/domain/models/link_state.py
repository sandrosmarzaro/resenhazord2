from datetime import datetime
from enum import StrEnum

from pydantic import BaseModel


class LinkStatus(StrEnum):
    # The gateway hasn't said anything yet.
    UNKNOWN = 'unknown'
    OPEN = 'open'
    LOST = 'lost'
    PAIRING = 'pairing'


class LinkState(BaseModel):
    """Whether WhatsApp is paired, as the gateway last told."""

    status: LinkStatus = LinkStatus.UNKNOWN
    since: datetime | None = None
    pairing_code: str | None = None
