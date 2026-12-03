from dataclasses import dataclass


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
