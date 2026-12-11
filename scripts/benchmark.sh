#!/usr/bin/env bash
# Regenerate docs/benchmarks.md from LIVE measurements on gpu-host.
#
# Usage (ON gpu-host, LAN shell):  bash scripts/benchmark.sh
#
# For each service the script: stops VRAM siblings, starts the container,
# waits for its health endpoint (timing the cold start), records
# `nvidia-smi` VRAM, then stops the container again — restoring the
# parked-by-design doctrine (`restart: "no"`).
#
# Requires: docker, nvidia-smi, curl. Writes docs/benchmarks.md in place.
set -euo pipefail
cd "$(dirname "$0")/.."

need() { command -v "$1" >/dev/null || { echo "missing: $1" >&2; exit 1; }; }
need docker; need nvidia-smi; need curl

OUT="docs/benchmarks.md"
DATE="$(date -u +%Y-%m-%d)"
VRAM_MB() { nvidia-smi --query-gpu=memory.used --format=csv,noheader,nounits | tr -d ' '; }

# id | container | health-url
SERVICES="
forge|forge-neo|http://127.0.0.1:7860/
kokoro|kokoro-tts|http://127.0.0.1:8880/health
qwen|qwen-tts|http://127.0.0.1:8881/health
chatterbox|chatterbox-tts|http://127.0.0.1:8882/health
inkling|strata-inkling|http://127.0.0.1:8001/health
gemma-e4b|llama-e4b|http://127.0.0.1:8080/health
gemma-26b|llama-26b|http://127.0.0.1:8081/health
"

wait_healthy() { # $1=url, $2=timeout-s -> prints seconds to ready, or FAIL
  local url=$1 timeout_s=$2 start now
  start=$(date +%s)
  while true; do
    if curl -sf -o /dev/null --max-time 5 "$url"; then
      now=$(date +%s); echo "$((now - start))"; return 0
    fi
    now=$(date +%s)
    if [ "$((now - start))" -ge "$timeout_s" ]; then echo "FAIL"; return 1; fi
    sleep 5
  done
}

{
echo "# Service benchmarks — measured live on gpu-host"
echo
echo "> Last measured: ${DATE}. Regenerate any time: \`bash scripts/benchmark.sh\`"
echo "> (runs on gpu-host; each service is stopped again afterwards)."
echo
echo "| id | container | cold start | VRAM while up |"
echo "|---|---|---|---|"
echo "$SERVICES" | grep '|' | while IFS='|' read -r id container url; do
  # park every sibling first — one heavy model at a time
  docker ps -q --filter 'name=forge-neo' --filter 'name=kokoro-tts' \
    --filter 'name=qwen-tts' --filter 'name=chatterbox-tts' \
    --filter 'name=strata-inkling' --filter 'name=llama-e4b' \
    --filter 'name=llama-26b' | xargs -r docker stop >/dev/null
  docker start "$container" >/dev/null
  # shellcheck disable=SC2064
  trap "docker stop '$container' >/dev/null 2>&1 || true" EXIT
  cold=$(wait_healthy "$url" 600 || true)
  vram=$(VRAM_MB)
  docker stop "$container" >/dev/null
  trap - EXIT
  if [ "$cold" = "FAIL" ]; then cold="did not become ready"; vram="n/a"; else cold="~${cold}s"; vram="~${vram} MiB"; fi
  echo "| \`$id\` | \`$container\` | $cold | $vram |"
done
echo
echo "Method: cold start = container start → first HTTP 200 on the health"
echo "endpoint. VRAM = \`nvidia-smi\` memory.used with only that service up."
} > "$OUT"
echo "wrote $OUT"
