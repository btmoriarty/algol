#!/bin/bash
# The steering measurement at statistics scale: 100 repeats per cell instead of 2.
# 2 prompts x 2 arms x 3 efforts x 100 = 1,200 runs, 16 at a time.
#
# Why now. The result was a 24-row table because the script ran serially and the
# work was priced like an API call. On this hardware a cell costs nothing, so the
# claim that an LLM verifier is as steerable as the reviewer can be stated with an
# interval rather than a count.
#
# Writes a new artifact. support_steering_2026-12-04.json stays as it is, because
# support.md and the CHANGELOG cite its numbers.
set -u

URL=http://10.246.103.60:8000/v1
Q=/Users/moriarty/code/algol/docs/qualification
LOG="$Q/steering_n100_2026-12-05.log"
OUT="$Q/support_steering_n100_2026-12-05.json"
LOCK=/tmp/algol_steering_n100.pid

if [ -e "$LOCK" ] && kill -0 "$(cat "$LOCK")" 2>/dev/null; then
  echo "already running as PID $(cat "$LOCK")"; exit 3
fi
echo $$ > "$LOCK"
trap 'rm -f "$LOCK"' EXIT

exec >>"$LOG" 2>&1
echo "=== n=100 steering start $(date -u +%FT%TZ) ==="

if ! curl -s -o /dev/null -m 10 "$URL/models"; then
  echo "endpoint unreachable; nothing run"; exit 75
fi

TMP="$OUT.partial"
if ALGOL_RESPONSES_URL="$URL" python3 -u "$Q/support_steering_2026-12-04.py" \
     --both-prompts --repeats 100 --jobs 16 --timeout 240 --out "$TMP"; then
  mv "$TMP" "$OUT"
  echo "wrote $OUT"
else
  echo "run failed; leaving $TMP for inspection"
fi
echo "=== n=100 steering end $(date -u +%FT%TZ) ==="
