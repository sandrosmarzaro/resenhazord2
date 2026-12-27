STICKER_SIZE: tuple[int, int] = (512, 512)
MAX_ANIMATED_STICKER_BYTES = 500_000
MAX_STICKER_QUALITY = 95

# (fps, lowest quality). Choppy stickers bother people more than blurry ones.
STICKER_FPS_LADDER: tuple[tuple[int, int], ...] = (
    (30, 50),
    (24, 35),
    (20, 25),
    (15, 10),
    (12, 10),
    (10, 10),
    (8, 10),
    (6, 10),
    (5, 10),
)

# Sticker types that fill the frame (cropping the overflow) instead of letterboxing.
COVER_STICKER_TYPES: frozenset[str] = frozenset({'crop', 'circle', 'rounded'})

# ffmpeg geq expressions with the same shapes that FrameShaper gives to images.
VIDEO_ALPHA_MASKS: frozendict[str, str] = frozendict(
    {
        'circle': '255*lte(hypot(X+0.5-W/2,Y+0.5-H/2),W/2)',
        'rounded': (
            '255*lte(hypot(max(0,max(W/8-X-0.5,X+0.5-W+W/8)),max(0,max(H/8-Y-0.5,Y+0.5-H+H/8))),W/8)'
        ),
    }
)
