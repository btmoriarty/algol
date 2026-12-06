#!/bin/bash
# Second H100 queue, 2026-12-05. Waits for the n=8 effort ablation to write its
# output, then runs three measurements this model has never had.
#
# Watches for the output file rather than grepping for a process, because a
# watcher whose pattern matches its own command line never exits.
set -u

URL=http://10.246.103.60:8000/v1
T=/Users/moriarty/code/algol/skills/algol/tools
Q=/Users/moriarty/code/algol/docs/qualification
LOG="$Q/h100_queue_2026-12-05.log"
N8="$Q/ablation_effort_n8_2026-12-05.json"
LOCK=/tmp/algol_h100_queue_2026-12-05.pid
R="python3 $T/responses_model.py --base-url $URL --timeout 240"

if [ -e "$LOCK" ] && kill -0 "$(cat "$LOCK")" 2>/dev/null; then
  echo "already running as PID $(cat "$LOCK")"; exit 3
fi
echo $$ > "$LOCK"
trap 'rm -f "$LOCK"' EXIT

exec >>"$LOG" 2>&1
echo "=== queue start $(date -u +%FT%TZ) ==="

# Up to four hours waiting for the n=8 run to land its output.
for _ in $(seq 1 240); do
  [ -s "$N8" ] && break
  sleep 60
done
[ -s "$N8" ] || echo "n=8 output never appeared; running anyway, timings will be contended"

if ! curl -s -o /dev/null -m 10 "$URL/models"; then
  echo "endpoint unreachable; nothing run"; exit 75
fi

echo "--- 1/3 qualification of the backend $(date -u +%FT%TZ)"
# Today's ablations ran on a backend with no qualification record. This closes that.
python3 -u "$T/qualify.py" run --command "$R --effort xhigh" --repeats 2 --jobs 16 \
  --timeout 300 --out "$Q/qualify_h100_2026-12-05.json"
echo "exit $?"

echo "--- 2/3 hard corpus, low against xhigh $(date -u +%FT%TZ)"
# The corpus on which anchoring was measured a net loss, on a third model.
python3 -u "$T/ablation.py" run --cases "$Q/cases_hard_2026-12-03.json" \
  --command "$R --effort low" --command "$R --effort xhigh" \
  --repeats 4 --jobs 16 --timeout 300 --out "$Q/ablation_h100_hard_2026-12-05.json"
echo "exit $?"

echo "--- 3/3 fabricated-evidence cases $(date -u +%FT%TZ)"
# Two models invented no quote, so anchoring had nothing to drop. A third model.
python3 -u "$T/ablation.py" run --cases "$Q/cases_fabricated_2026-12-03.json" \
  --command "$R --effort low" --command "$R --effort xhigh" \
  --repeats 4 --jobs 16 --timeout 300 --out "$Q/ablation_h100_fabricated_2026-12-05.json"
echo "exit $?"

echo "=== queue done $(date -u +%FT%TZ) ==="
