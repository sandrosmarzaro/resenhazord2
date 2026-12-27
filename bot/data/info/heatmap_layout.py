"""Sizes, positions and colours of the market heatmap, in pixels."""

HEADER_HEIGHT = 140
MARGIN = 12
SECTOR_GAP = 2
TILE_GAP = 1
BACKGROUND = (22, 24, 31)
TEXT = (255, 255, 255)
SECTOR_TEXT = (190, 194, 204)
TITLE_SIZE = 46
EXTREMES_SIZE = 32
TITLE_Y = 22
EXTREMES_Y = 84
SECTOR_SIZES = range(11, 17)
SECTOR_STRIP = 22
SECTOR_INDENT = 4
# A sector shorter than this many strips keeps its height for the tiles.
SECTOR_STRIPS_TO_LABEL = 3
# Ticker sizes: with the change below it, then alone.
PAIR_SIZES = range(12, 61)
TICKER_SIZES = range(9, 13)
CHANGE_SCALE = 0.8
# A label keeps this share of the tile's short side clear, and at least the padding.
LABEL_MARGIN = 0.05
LABEL_PADDING = 1
# Below any real change: the header writes every rise and fall in the scale's end colours.
HEADER_SATURATION = 1e-9
