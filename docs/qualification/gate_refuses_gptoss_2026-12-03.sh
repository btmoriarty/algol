#!/bin/bash
# End-to-end check, 2026-12-03: the gate, run with --enforce and --require-qualification,
# refuses a model command whose qualification is below the bar. It builds a throwaway
# repository with one change (a query built by string concatenation), runs the gate with
# gpt-oss:20b as the policy reviewer and the qualification measured that day, and prints
# the gate's output and exit code.
set -u
ALGOL="$(cd "$(dirname "$0")/../.." && pwd)"
T="$ALGOL/skills/algol/tools"
QUAL="$ALGOL/docs/qualification/qualify_2026-12-03_gptoss-low.json"
CMD="python3 $T/ollama_model.py gpt-oss:20b --think low"
WORK="$(mktemp -d)"
trap 'rm -rf "$WORK"' EXIT
cd "$WORK" || exit 2
git init -q -b main
git config user.email demo@example.invalid
git config user.name demo
mkdir -p app
printf 'def total(rows):\n    return sum(r["amount"] for r in rows)\n' > app/reports.py
python3 "$T/init.py" --root . --project demo --compile > /dev/null
git add -A && git commit -q -m base
git checkout -q -b change
cat >> app/reports.py <<'EOF'


def order_report(db, request):
    order_id = request.args.get("id", "0")
    return db.query("SELECT sku, qty FROM lines WHERE order_id = " + order_id)
EOF
git add -A && git commit -q -m change
python3 "$T/gate.py" --base main --run-policy-review "$CMD" --enforce --require-qualification "$QUAL" --dry-run 2>&1
echo "gate exit $?"
