from dataclasses import dataclass
from datetime import date


@dataclass(frozen=True)
class Rect:
    x: float
    y: float
    width: float
    height: float

    @property
    def area(self) -> float:
        return self.width * self.height

    def inset(self, margin: float) -> Rect:
        return Rect(
            self.x + margin,
            self.y + margin,
            max(self.width - 2 * margin, 0),
            max(self.height - 2 * margin, 0),
        )


@dataclass(frozen=True)
class Quote:
    ticker: str
    sector: str
    change: float | None
    market_cap: float | None
    traded: float


@dataclass(frozen=True)
class MarketScan:
    index_change: float
    live: bool
    session: date
    quotes: frozendict[str, Quote]


@dataclass(frozen=True)
class B3Paper:
    ticker: str
    company: str
    sector: str
    weight: float
