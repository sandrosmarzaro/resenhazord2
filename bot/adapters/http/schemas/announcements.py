from uuid import UUID

from pydantic import AwareDatetime, BaseModel, ConfigDict, Field

from bot.adapters.http.schemas.staff import OnePlatform


class AnnouncementBody(BaseModel):
    model_config = ConfigDict(extra='forbid', str_strip_whitespace=True)

    # What Telegram takes under an attachment, the smallest limit of the three.
    text: str = Field(min_length=1, max_length=1024)
    platforms: set[OnePlatform] = Field(min_length=1)


class NewAnnouncement(BaseModel):
    id: UUID


class ScheduleBody(BaseModel):
    model_config = ConfigDict(extra='forbid')

    at: AwareDatetime
