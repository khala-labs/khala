#!/usr/bin/env bash
# Start the measurement server for the follow-up and rewrite measurements (records/plans/2026-12-03-*).
#
#   bash scripts/measure_server.sh <today|relaxed> <recording-dir-name>
#
# - Runs from nexus/. Needs nexus-db, nexus-ollama and nexus-embed up
#   (`docker compose --profile embed start nexus-db nexus-ollama nexus-embed`) and the keyless bridge
#   running on the host (`NEXUS_LLM_BRIDGE_TIMEOUT=900 python -m nexus.tools.claude_llm_bridge`).
# - The dev token is fresh on every start and never printed. Clients inside the container read it from
#   $NEXUS_DEV_TOKEN (`docker exec nexus-measure-app sh -c '... --token "$NEXUS_DEV_TOKEN"'`).
# - The rewrite timeout is raised to 120 seconds: the keyless backend misses the 6-second production
#   budget, and every rewrite would time out (followup-baseline plan §5).
# - `relaxed` also lifts the rewriter's length multiple (followup-rewrite-length plan §2).
# - FOLLOWUP_DIR names the folder under tests/eval/local/ that the measurement scripts write to.
# - Stop with `docker stop nexus-measure-app` (the container is started with --rm).
set -euo pipefail
mode="${1:?usage: measure_server.sh <today|relaxed> <recording-dir-name>}"
dir="${2:?usage: measure_server.sh <today|relaxed> <recording-dir-name>}"
case "$mode" in today) patch="" ;; relaxed) patch="r.MAX_GROWTH=1e9; " ;; *) echo "unknown mode: $mode" >&2; exit 2 ;; esac
if [[ ! "$dir" =~ ^[A-Za-z0-9][A-Za-z0-9_-]*$ ]]; then
  echo "recording directory must be a name under tests/eval/local" >&2
  exit 2
fi
cd "$(dirname "$0")/.."
docker rm -f nexus-measure-app >/dev/null 2>&1 || true
NEXUS_DEV_TOKEN="$(python -c 'import secrets;print(secrets.token_urlsafe(32))')"
export NEXUS_DEV_TOKEN
docker compose run -d --rm --no-deps -p 127.0.0.1:8000:8000 --name nexus-measure-app \
  -e NEXUS_DEV_TOKEN -e NEXUS_LLM_PROVIDER=anthropic -e NEXUS_DEV_LLM_PROVIDER=claude-code \
  -e NEXUS_DEV_READ_TENANTS=default,ko_eval_packa \
  -e FOLLOWUP_DIR="$dir" --entrypoint python nexus-app \
  -c "import nexus.search.rewrite as r; r.rewrite.__kwdefaults__['timeout_s']=120.0; ${patch}import uvicorn; uvicorn.run('nexus.api:app', host='0.0.0.0', port=8000)" >/dev/null
last=""
for _ in $(seq 1 60); do
  if last="$(docker exec nexus-measure-app sh -c 'cd /app && python -m scripts.measure_server_check' 2>&1)"; then
    echo "server up ($mode, FOLLOWUP_DIR=$dir)"; exit 0
  fi
  sleep 2
done
echo "measurement server, evaluation corpus or keyless bridge did not become ready" >&2
# The last check names what failed (configuration, corpus or bridge); show its final lines.
printf '%s\n' "$last" | tail -n 5 >&2
docker rm -f nexus-measure-app >/dev/null 2>&1 || true
exit 1
