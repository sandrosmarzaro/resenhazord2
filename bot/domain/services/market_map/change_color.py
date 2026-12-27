import math

from bot.data.info.market_map import CHANGE_COLORS, Rgb


class ChangeColor:
    @staticmethod
    def of(change: float, saturation: float) -> Rgb:
        # -saturation lands on the first stop, 0 on the middle one, +saturation on the last.
        middle = (len(CHANGE_COLORS) - 1) / 2
        position = middle + middle * max(-1.0, min(1.0, change / saturation))
        lower = min(math.floor(position), len(CHANGE_COLORS) - 2)
        blend = position - lower
        low, high = CHANGE_COLORS[lower], CHANGE_COLORS[lower + 1]
        return (
            round(low[0] + (high[0] - low[0]) * blend),
            round(low[1] + (high[1] - low[1]) * blend),
            round(low[2] + (high[2] - low[2]) * blend),
        )
