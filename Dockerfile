# Pinned by digest: the bare python:3.15-alpine tag moved to Alpine 3.25 and swapped
# ffmpeg 8.1 for 9.1 under a running bot (#528). apk only serves patch releases within
# an Alpine branch, so this pin also holds ffmpeg and nodejs to their minor versions.
FROM python:3.15.3-alpine3.25@sha256:ea999940db7b53a00bca06859e4f9e029f432f6c9a30a5138ef3a6e74925d568 AS builder

COPY --from=ghcr.io/astral-sh/uv:0.13.7 /uv /uvx /bin/

ENV UV_COMPILE_BYTECODE=1
ENV UV_LINK_MODE=copy
ENV UV_PYTHON_DOWNLOADS=0
# protobuf publishes no musl wheel, so on Alpine uv takes the pure-Python one, and encoding
# telemetry then costs more CPU than running the command (#606). Build its C extension.
ENV UV_NO_BINARY_PACKAGE=protobuf

RUN apk add --no-cache \
    gcc \
    g++ \
    musl-dev \
    libffi-dev \
    libsodium-dev \
    jpeg-dev \
    zlib-dev \
    freetype-dev \
    libpng-dev \
    libwebp-dev \
    openjpeg-dev \
    tiff-dev

WORKDIR /app
RUN --mount=type=cache,target=/root/.cache/uv \
    --mount=type=bind,source=uv.lock,target=uv.lock \
    --mount=type=bind,source=pyproject.toml,target=pyproject.toml \
    uv sync --frozen --no-install-project --no-dev
COPY . /app
RUN --mount=type=cache,target=/root/.cache/uv \
    uv sync --frozen --no-dev
# UV_COMPILE_BYTECODE only covers site-packages. The app runs as nonroot and cannot
# write __pycache__ into /app, so without this every boot recompiles the whole bot.
RUN python -m compileall -q bot migrations

FROM python:3.15.3-alpine3.25@sha256:ea999940db7b53a00bca06859e4f9e029f432f6c9a30a5138ef3a6e74925d568 AS production

# The host's ./secrets mount belongs to these ids. Created before any package, so one that
# adds its own system user can't take them.
RUN addgroup -S -g 102 nonroot && adduser -S -u 101 -G nonroot nonroot

# upgrade pulls patched busybox and sqlite-libs that the pinned base image predates.
RUN apk upgrade --no-cache \
    && apk add --no-cache \
    ffmpeg \
    curl \
    libjpeg-turbo \
    libwebp \
    freetype \
    libpng \
    openjpeg \
    tiff \
    libffi \
    libsodium \
    ttf-dejavu \
    font-noto-emoji \
    # yt-dlp solves YouTube's n challenge in JavaScript. The floor (CVE-2026-143945) also
    # changes this layer's text, so the gha build cache can't hand back an older nodejs.
    'nodejs>=26.15.1-r0'

COPY --from=builder /app /app

ENV PATH="/app/.venv/bin:$PATH"

USER nonroot

WORKDIR /app

EXPOSE 8000
CMD ["uvicorn", "bot.main:app", "--host", "0.0.0.0", "--port", "8000"]
