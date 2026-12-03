#!/bin/bash
# Rerun of the 2026-12-03 high-effort gpt-oss ablation, whose first attempt was stopped by
# SIGTERM before it wrote results. Waits for another ollama job (a PID) to end first, so two
# local models do not share the machine. Run from anywhere.
set -u
cd "$(dirname "$0")/../.." || exit 2
WAIT_PID="${1:-}"
if [ -n "$WAIT_PID" ]; then
  while kill -0 "$WAIT_PID" 2>/dev/null; do
    [ "$SECONDS" -lt 50400 ] || { echo "gave up: job $WAIT_PID still running after 14 hours"; exit 1; }
    sleep 60
  done
fi
T=skills/algol/tools
D=docs/qualification
echo "starting: $(date -u +%Y-%m-%dT%H:%M:%SZ)"
python3 "$T/ablation.py" run --command "python3 $T/ollama_model.py gpt-oss:20b --think high" \
  --repeats 2 --jobs 2 --timeout 1800 \
  --out "$D/ablation_2026-12-03_gptoss-high.json" > "$D/ablation_2026-12-03_gptoss-high.log" 2>&1
echo "ablation exit $?: $(date -u +%Y-%m-%dT%H:%M:%SZ)"
