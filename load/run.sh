#!/bin/sh
# Runs one scenario of command_path.js. Results go to Grafana Cloud by remote write when
# its credentials are set, and to the end-of-test summary either way.
set -eu
scenario="$1"
testid="${scenario}-$(date -u +%Y%m%dT%H%M%SZ)"
if [ -n "${K6_PROMETHEUS_RW_PASSWORD:-}" ]; then
  set -- --out experimental-prometheus-rw
  echo "remote write on, filter Grafana by testid=${testid}"
else
  set --
  echo "remote write off (GRAFANA_PROM_WRITE_TOKEN unset), summary only"
fi
exec k6 run "$@" -e LOAD_SCENARIO="$scenario" -e LOAD_TESTID="$testid" command_path.js
