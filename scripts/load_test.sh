#!/usr/bin/env bash
# Runs one k6 load scenario against a throwaway local stack, then removes it with its
# volumes (docs/load-testing.md).
# Usage: load_test.sh steady|ramp|spike|soak|errors [pure|api]
set -euo pipefail

scenario="${1:?usage: load_test.sh steady|ramp|spike|soak|errors [pure|api]}"
export LOAD_MIX="${2:-pure}"
if [[ "$scenario" == errors ]]; then
  # Only the api mix calls the stub the faults are injected into.
  LOAD_MIX="${2:-api}"
  export LOAD_ERROR_RATE="${LOAD_ERROR_RATE:-0.2}" LOAD_TIMEOUT_RATE="${LOAD_TIMEOUT_RATE:-0.05}"
fi
root="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
compose=(docker compose -p resenhazord2-load -f "$root/load/compose.yml")
# Compose hands k6 only the Grafana variables load/compose.yml names from this file.
if [[ -f "$root/.env" ]]; then
  compose+=(--env-file "$root/.env")
fi

bot_memory() {
  docker stats --no-stream --format "bot memory $1: {{.MemUsage}}" "$("${compose[@]}" ps -q bot)"
}

finish() {
  bot_memory after || true
  "${compose[@]}" down --volumes --remove-orphans
}
trap finish EXIT

"${compose[@]}" up --build --detach --wait bot
# The same queue caps as production, applied as the edge deploy does.
"${compose[@]}" exec -T rabbitmq sh -s <"$root/observability/rabbitmq/policies.sh"
bot_memory before
"${compose[@]}" run --build --rm k6 "$scenario"
