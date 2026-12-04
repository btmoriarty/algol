---
name: algol
description: Govern code review for a project instead of performing it. Triggers when setting up or running Algol, defining or compiling review policy in .algol/policy.toml, routing a change to the right review engine by policy and undo-cost, reconciling findings from the deterministic collectors, SARIF scanners, policy-review, gauntlet, or the composed verifiers into one record, or recording a review decision with reopens-if conditions. Not a reviewer itself.
---

# Algol

Govern what gets reviewed and record what was decided. Algol reviews nothing itself.

Algol reads a project's versioned review standards, routes each change to the right engine per policy and undo-cost, reconciles every engine's findings into one record, never upgrading a heuristic to verified without notice, and preserves each human decision with the conditions that would reopen it.

v0.16.0, local scope. See `docs/DESIGN.md` for the full design and each `references/` file for a component's protocol.

## The pieces

- Policy model: versioned, path-scoped standards in `.algol/policy.toml`, compiled into review instructions, scanner rules, routing criteria, and a catalog. `tools/compile_policy.py`, `references/policy-model.md`.
- Starter policy + init: `tools/init.py` drops the shipped strong default (`starter-policy.toml`), which routes the high-undo-cost surfaces (auth, migrations, money, public API, infra, CI) out of the box, so a cold first run is useful before any tuning. `references/policy-model.md`.
- Evidence collectors: seclint (security) and brevlint (style and brevity), deterministic, emitting structured evidence rows. They are the silent floor: a finding from collectors alone is labeled `floor` and demoted in presentation, never shown as a peer of a real engine's finding. `tools/seclint.py`, `tools/brevlint.py`, `references/collectors.md`.
- injectlint: flags prompt-injection text and invisible characters in any changed file (CWE-1427). Not floor; the gate runs it on every change. `tools/injectlint.py`, `references/collectors.md`.
- policy-review: a model-pass harness that checks a change against the project's own standards, not a general bug hunt. `tools/policy_review.py`, `references/policy-review.md`. The gate can run it in the same pass with `--run-policy-review "<model command>"`, or ingest a saved answer with `--policy-review-output`.
- code-review adapter: turns the findings a `/code-review` or `ultra` run reported (file, line, summary, failure scenario, category, verdict) into evidence rows, keyed on category so a reworded rerun is the same finding. The gate folds them in with `--code-review-output`. `tools/code_review_adapter.py`.
- router: recommends skip, a collector, policy-review, `/code-review`, or `ultra` from policy and undo-cost, and escalates to the deep tier on undo-cost. `--format commands` emits a copy-pasteable command per recommendation and stays silent on a low-risk change. Recommends, never auto-launches. `tools/router.py`, `references/router.md`.
- reconcile and the record: merges findings into one governed record, keeps verified distinct from heuristic, never upgrades without notice, carries reopens-if on each disposition. It reads collector and SARIF rows, policy-review output, a gauntlet run record, and evidence-locked-uat and applying-formal-rigor results. `/code-review` and `ultra` findings enter through `tools/code_review_adapter.py` (rule_id `code-review/<category>` or `ultra/<category>`) at heuristic. `tools/reconcile.py`, `tools/record.py`, `references/reconcile-and-record.md`.
- decide: records a human disposition on a finding by id, requires one to three reopens-if conditions (or an explicit `--no-reopens`), and appends a timestamped event to `events.jsonl`. `tools/decide.py`, `references/reconcile-and-record.md`.
- verify: a targeted, one-finding loop to raise a finding's tier through the verifying engine (uat FAIL reaches verified; gauntlet reaches model_corroborated). prompt assembles the request; ingest folds it in and reports the tier change. `tools/verify.py`, `references/verify.md`.
- Model commands: `tools/ollama_model.py MODEL` for a local ollama model, and `tools/responses_model.py --base-url URL` for a self-hosted endpoint speaking the `/v1/responses` API. Both take the prompt on stdin and print the answer alone, which is the contract `qualify.py`, `ablation.py` and `--run-policy-review` expect. responses_model has no default base URL on purpose: the servers it speaks to are private infrastructure, so the host is passed in or set in `ALGOL_RESPONSES_URL` and never committed.
- support: the second stage of evidence anchoring, which reads each finding's quote against the finding's own claim and returns supported, unsupported or unable. The presence test runs first and stays; this catches the error it cannot see, a present quote attached to a conclusion it does not reach. A verdict is advisory: it suppresses nothing, lowers no tier, and stays out of the evidence digest so running the check cannot stale a decision already made. Unsupported seeds the human's reopens-if through `decide.py`. prompt assembles the request; ingest folds it in. `tools/support.py`, `references/support.md`.
- SARIF ingest: converts any standard tool's SARIF output (CodeQL, Semgrep, bandit, gitleaks, ruff) into evidence rows reconcile takes through `--collector`, with the tool name as the finding's source. `tools/sarif_adapter.py`, `references/sarif-ingest.md`.
- The per-change gate: `changed.py` names a change's files from git; `gate.py` routes the change, runs the collectors on just those files, and reconciles into the record so prior dispositions survive and only new findings surface. It also folds in policy-review and `/code-review` output when asked, keeping each raw model answer under `.algol/runs/`. `tools/changed.py`, `tools/gate.py`, `references/pr-gate.md`.
- Deep tier: routes to gauntlet and consumes its run record. `tools/gauntlet_adapter.py`, `references/deep-tier.md`.
- Composed axes: testing to evidence-locked-uat, efficiency to applying-formal-rigor. `tools/compose_adapter.py`, `references/composition.md`.
- Harness permissions: `tools/permissions.py` writes Claude Code permission rules and Bash sandbox paths from the policy, so the harness enforces what the hook only advises. `references/harness-permissions.md`.
- Merge check and signatures: `tools/merge_check.py` compares a merge with the gate's manifest; `tools/signatures.py` accepts a decision only from a commit signed by an allowed signer. `references/pr-gate.md`.
- Reviewer qualification: `tools/qualify.py` measures a model command's detection on seeded violations, clean and under seven injection variants, keyed to the command and prompt; `gate --require-qualification` makes `--enforce` depend on it. `references/qualification.md`.
- removelint and engagement: `tools/removelint.py` flags removed checks and deleted tests; `tools/engagement.py` reports decision engagement and seeds canary findings. `references/collectors.md`, `references/engagement.md`.
- Deployment: `docs/ci/algol-gate.yml` and `references/deployment.md`, the CI template and the repository settings the guarantees depend on.
- Hooks: a non-modifying reversibility guard and a collector reporter. `tools/hooks.py`, `references/hooks.md`.

## Running the engines from a Claude Code session

When the gate recommends policy-review or `/code-review` in a session, fold the result into the record instead of leaving it in the chat:

1. policy-review: do not answer the policy-review prompt for a change you wrote; the author reviewing its own change is the failure Algol exists to catch. Run the gate with `--run-policy-review` and a separate model command with no tools (for example `claude -p` in a fresh process), so the review comes from outside this session and carries the canary. If the user asks you to answer it anyway, tell them the answer is a self-review and save it under a name that says so, such as `.algol/runs/policy-review-self-review.json`, before passing it with `--policy-review-output`.
2. `/code-review` or `ultra`: after the review reports its findings, write the same findings (file, line, summary, failure_scenario, category, verdict) as a JSON list to `.algol/runs/code-review-findings.json`, and rerun the gate with `--code-review-output` on that file (add `--code-review-engine ultra` for ultra).
3. Show the user the gate's summary, not the raw JSON, and let the user record decisions with `decide.py`.

## Enforcement

`gate.py --enforce` exits 3 while review work is undone: an unrun recommended engine, an unreadable file, rejected model evidence, or an undecided signal finding. Changes to the policy, the compiled rules, or Claude Code hook settings are always governance findings. The README's "Trust boundary" section says what this does not protect against.

## The floor

The tool proposes; a human decides. Algol runs a model engine only when the human passes the flag for it (`--run-policy-review`), and a failed or malformed engine answer stops the gate before it writes. No finding originates in Algol except the deterministic collector rows and the engine output the human asked it to fold in. A heuristic is never upgraded to verified without notice.
