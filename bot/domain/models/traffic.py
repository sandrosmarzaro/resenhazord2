from pydantic import BaseModel


class Tally(BaseModel):
    name: str
    count: int


class Probes(BaseModel):
    """Who asked for the paths only scanners want (ADR 0018)."""

    total: int
    paths: list[Tally]
    countries: list[Tally]
    regions: list[Tally]
    networks: list[Tally]
    addresses: list[Tally]
    user_agents: list[Tally]


class Blocked(BaseModel):
    """What the firewall stopped before it reached anything."""

    total: int
    paths: list[Tally]
    countries: list[Tally]
    networks: list[Tally]
    sources: list[Tally]


class Traffic(BaseModel):
    probes: Probes
    blocked: Blocked
    visitors: list[Tally]
