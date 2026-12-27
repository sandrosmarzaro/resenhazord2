from datetime import datetime

from pydantic import BaseModel

from bot.domain.models.usage.traffic import Tally


class HourTally(BaseModel):
    command: str
    # From 0 to 23, in Brasília.
    hour: int
    count: int


class UsageMap(BaseModel):
    hours: list[HourTally]
    # Every country of the period and platform, whichever one is chosen.
    countries: list[Tally]


class Visitor(BaseModel):
    address: str
    asked: int
    refused: int
    last_hour: datetime
