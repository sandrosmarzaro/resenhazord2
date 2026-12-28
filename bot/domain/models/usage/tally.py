from pydantic import BaseModel


class Tally(BaseModel):
    name: str
    count: int
