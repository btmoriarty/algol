#!/bin/bash
# Unattended H100 driver, 2026-12-05. Two jobs, in order, raw output saved per job.
# Aborts before spending anything if the endpoint is unreachable, because on
# 2026-12-05 a run with the VPN down produced only errors and would have
# overwritten a good measurement with them.
set -u

URL="${ALGOL_RESPONSES_URL:-http://10.246.103.60:8000/v1}"
QD=/Users/moriarty/code/algol/docs/qualification
LOG="$QD/h100_2026-12-05.log"
STEER_JSON="$QD/support_steering_2026-12-04.json"
LOCK=/tmp/algol_h100_2026-12-05.pid

if [ -e "$LOCK" ] && kill -0 "$(cat "$LOCK")" 2>/dev/null; then
  echo "another driver is already running as PID $(cat "$LOCK")"; exit 3
fi
echo $$ > "$LOCK"
trap 'rm -f "$LOCK"' EXIT

exec >>"$LOG" 2>&1
echo "=== driver start $(date -u +%FT%TZ) url=$URL ==="

if ! curl -s -o /dev/null -m 10 "$URL/models"; then
  echo "endpoint unreachable; the VPN is down. Nothing run, nothing overwritten."
  exit 75
fi
echo "endpoint answered"

# Job 1: the owed single-invocation steering comparison, 24 cells.
# Written to a temp file and moved into place only on success, so a failed run
# cannot replace the committed merged artifact.
TMP="$QD/.steering_rerun.$$.json"
echo "--- job 1: steering rerun $(date -u +%FT%TZ)"
if ALGOL_RESPONSES_URL="$URL" python3 -u \
     "$QD/support_steering_2026-12-04.py" --both-prompts --timeout 240 --out "$TMP"; then
  mv "$TMP" "$STEER_JSON"
  echo "job 1 done; replaced $STEER_JSON with a single-invocation run"
else
  rm -f "$TMP"
  echo "job 1 failed; $STEER_JSON left as it was"
fi

# Job 2: control ablation across the server's three reasoning efforts, 3 repeats.
# This is the long one and the one that keeps the GPU busy.
A=/Users/moriarty/code/algol/skills/algol/tools
R="python3 $A/responses_model.py --base-url $URL --timeout 240"
echo "--- job 2: ablation sweep $(date -u +%FT%TZ)"
ALGOL_RESPONSES_URL="$URL" python3 -u "$A/ablation.py" run \
  --command "$R --effort low" \
  --command "$R --effort medium" \
  --command "$R --effort xhigh" \
  --repeats 3 --jobs 4 --timeout 300 \
  --out "$QD/ablation_h100_2026-12-05.json"
echo "job 2 exit $?"

echo "=== driver done $(date -u +%FT%TZ) ==="
