FROM oven/bun:1.4.5-alpine@sha256:da816670775f4c2b4e990b6b1847cf5540dcdc721a42033dd331ce7a88ba6a3b AS builder

RUN apk add --no-cache git ca-certificates

WORKDIR /app
COPY package.json bun.lock ./
COPY patches ./patches
RUN bun install --frozen-lockfile

FROM oven/bun:1.4.5-alpine@sha256:da816670775f4c2b4e990b6b1847cf5540dcdc721a42033dd331ce7a88ba6a3b AS production

# upgrade pulls patched busybox and openssl that the pinned base image predates.
RUN apk upgrade --no-cache \
    && apk add --no-cache ca-certificates \
    && addgroup -S nonroot && adduser -S -G nonroot nonroot

WORKDIR /app
COPY --chown=nonroot:nonroot --from=builder /app/node_modules ./node_modules
COPY --chown=nonroot:nonroot . .

USER nonroot

CMD ["bun", "run", "start"]
