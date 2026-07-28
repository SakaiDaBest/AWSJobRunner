#!/usr/bin/env bash
# Demo script: happy path, optional load test, optional DLQ poison pill.
set -euo pipefail

API="${API:-}"
LOAD=0
POISON=0

usage() {
  cat <<EOF
Usage: API=https://xxxx.execute-api.region.amazonaws.com ./scripts/demo.sh [--load] [--poison]

Options:
  --load     Submit 20 echo jobs concurrently (KEDA scale demo)
  --poison   Submit a crash_me job (DLQ demo)
EOF
}

for arg in "$@"; do
  case "$arg" in
    --load) LOAD=1 ;;
    --poison) POISON=1 ;;
    -h|--help) usage; exit 0 ;;
  esac
done

if [[ -z "$API" ]]; then
  if [[ -d terraform ]]; then
    API="$(cd terraform && terraform output -raw api_endpoint 2>/dev/null || true)"
  fi
fi

if [[ -z "$API" ]]; then
  echo "Set API to your HTTP API endpoint (terraform output api_endpoint)" >&2
  exit 1
fi

echo "==> API: $API"

submit() {
  local body="$1"
  curl -sS -X POST "$API/jobs" \
    -H 'content-type: application/json' \
    -H "x-correlation-id: demo-$(date +%s)" \
    -d "$body"
  echo
}

echo "==> Happy path: echo job"
RESP="$(submit '{"task":"echo","payload":{"hello":"platform"}}')"
echo "$RESP"
JOB_ID="$(python3 -c 'import json,sys; print(json.load(sys.stdin)["job_id"])' <<<"$RESP")"

echo "==> Polling GET /jobs/$JOB_ID"
for _ in $(seq 1 30); do
  STATUS_JSON="$(curl -sS "$API/jobs/$JOB_ID")"
  STATUS="$(python3 -c 'import json,sys; print(json.load(sys.stdin).get("status",""))' <<<"$STATUS_JSON")"
  echo "    status=$STATUS"
  if [[ "$STATUS" == "completed" || "$STATUS" == "failed" ]]; then
    echo "$STATUS_JSON"
    break
  fi
  sleep 3
done

if [[ "$LOAD" -eq 1 ]]; then
  echo "==> Load: 20 concurrent echo jobs"
  for i in $(seq 1 20); do
    submit "{\"task\":\"echo\",\"payload\":{\"n\":$i}}" >/dev/null &
  done
  wait
  echo "Submitted 20 jobs. Watch: kubectl get pods -w"
fi

if [[ "$POISON" -eq 1 ]]; then
  echo "==> Poison pill (expect DLQ after 3 receives)"
  submit '{"task":"crash_me","payload":{}}'
fi

echo "==> Done"
