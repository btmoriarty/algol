#!/bin/bash
# The 2026-12-03 follow-up runs on gpt-oss:20b, in sequence on one local ollama:
# 1. qualify.py at low reasoning effort, the setting of the first ablation;
# 2. the ablation again at high reasoning effort.
# Run from the repository root. Each step writes its JSON and a log beside this script.
set -u
cd "$(dirname "$0")/../.." || exit 2
T=skills/algol/tools
M="python3 $PWD/$T/ollama_model.py gpt-oss:20b"
D=docs/qualification

python3 "$T/qualify.py" run --command "$M --think low" --repeats 2 --jobs 2 --timeout 900 \
  --out "$D/qualify_2026-12-03_gptoss-low.json" > "$D/qualify_2026-12-03_gptoss-low.log" 2>&1
echo "qualify exit $?"

python3 "$T/ablation.py" run --command "$M --think high" --repeats 2 --jobs 2 --timeout 1800 \
  --out "$D/ablation_2026-12-03_gptoss-high.json" > "$D/ablation_2026-12-03_gptoss-high.log" 2>&1
echo "ablation exit $?"
