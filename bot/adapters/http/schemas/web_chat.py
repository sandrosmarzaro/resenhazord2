from pydantic import BaseModel, ConfigDict, Field

from bot.domain.models.contents.web_answer import AnswerKind


class WebChatInfo(BaseModel):
    site_key: str


class VisitorCheck(BaseModel):
    model_config = ConfigDict(extra='forbid')

    # As long as Turnstile makes them.
    token: str = Field(max_length=2048, repr=False)


class WebChatMessage(BaseModel):
    model_config = ConfigDict(extra='forbid')

    text: str = Field(min_length=1, max_length=200)
    # The browser's, as in America/Sao_Paulo. It may be an old name that the server's list
    # no longer has, so only its shape is checked.
    timezone: str = Field(default='', max_length=64, pattern=r'^[\w+/-]*$')


class ChatPart(BaseModel):
    text: str
    # In base64. The browser finds out the format by itself.
    image: str | None
    # In base64, always MP3.
    audio: str | None


class WebChatAnswer(BaseModel):
    kind: AnswerKind
    parts: list[ChatPart]
