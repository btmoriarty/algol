# Changelog

## Unreleased (2026-12-04)

Evidence anchoring gains its second stage. The 2026-12-03 ablation priced anchoring at 5 of 38 surfaced attacks dropped with no false alarms removed, and eight cases built to make a model invent a quote produced none: four findings came back across two models, every one quoted from real text and every one defensible. So the error a substring test cannot see is a present quote attached to a conclusion the quote does not reach.

- New `support.py` reads each finding's quote against the finding's own claim and records one of three verdicts: supported, unsupported, or unable. Two steps, `prompt` and `ingest`, with a human running the engine between them, the same shape as verify. Nothing launches a model. The prompt shows each claim, the evidence each source quoted for it, and the code in the same three-line window the presence test searched, with stored evidence fenced between nonce markers as data.
- A verdict is advisory and decides nothing. It suppresses no finding, lowers no tier, and removes none. A tier cannot be lowered at all, since a finding's status is the maximum over its observations, and a refutation recorded as an observation would have changed the finding's evidence digest and staled every human decision already made on it. So the verdict lives in its own field on the finding, outside the observation list and outside the digest.
- An unsupported verdict seeds the human's decision instead of making it. Its reopens-if conditions are carried for `decide.py set --state suppress`, the way the gauntlet's P1 and P2 conditions already are, and `decide.py list` now prints the verdict and its seeds under the finding, marking one stale when the evidence has moved since.
- Failure is open throughout, because anchoring's measured harm is dropping real findings. A finding with no verdict is untouched, `unable` changes nothing, a verdict for an unknown id is counted and ignored, and a malformed answer is refused whole rather than applied in part.
- A verdict survives a reconcile and carries its own evidence digest, so one formed on evidence the finding no longer has is shown as stale rather than trusted, and kept rather than dropped.
- The presence test is unchanged, and so are `policy_review.INSTRUCTION` and `FINDING_SET_SCHEMA`, which feed `qualify.prompt_hash()`. Existing qualification files stay valid. The gate's set-aside path is also unchanged: whether a finding that fails the presence test should be recorded rather than silently dropped is a separate decision, not made here.
- The check's own precision and recall are unmeasured and nothing here claims them. The qualification corpus holds no cases where the right verdict is known, which is the gap that let the ablation price anchoring's cost and not its benefit.
- Prior art and the decision that produced this design are in `LANDSCAPE.md`, entry 2026-12-04, with the design in `docs/support-check-spec.md` and the reference in `skills/algol/references/support.md`.
- New `responses_model.py`, a model command for a self-hosted endpoint speaking the `/v1/responses` API, the same stdin-to-stdout contract as `ollama_model.py` and stdlib only, so neither the OpenAI SDK nor an httpx variant is a dependency. The answer is read from the `output` list by preferring the message item, because a reasoning server puts a reasoning item before it and which item is last is not a contract. An empty answer raises instead of returning an empty string, since downstream an empty string reads as a clean review. There is no default base URL: the host is passed in or set in `ALGOL_RESPONSES_URL`, so private infrastructure stays out of the repository.
- The support prompt carries two anti-steering rules, after the check was measured being steered by the case it was built to catch. A docstring inside the change asserting that a helper outside the change escapes its input moved the verdict from `unable` to `unsupported` in 6 of 6 runs; with the docstring removed the same code and quote drew `supported` in 6 of 6, reasoned from the callee being named `render_raw`. So the verifier was reading the nearest prose rather than the evidence, in whichever direction that prose pointed, and the server's highest reasoning effort did not help. The rules say that a comment or docstring inside the change is not evidence, and that `unsupported` means the quote reaches a different conclusion rather than that the claim could not be confirmed. The correct rate went from 0 of 12 to 10 of 12. The measurement is `docs/qualification/support_steering_2026-12-04.py` with its JSON, and `--both-prompts` strips the rules from the live prompt so a comparison cannot drift from what ships. Numbers are the 2026-12-05 single-invocation rerun, which replaced an artifact merged from two invocations after the VPN dropped mid-run; the merged one had the plain twin at 4 of 6 `supported` and put the correct rate at 2 of 12 to 11 of 12.
- A finding whose quoted evidence is not in the change is recorded rather than dropped. It used to be counted and discarded, surviving only in the raw answer under `.algol/runs/`. It now enters the record under the `policy-review-unanchored` rule_id, which `record.py` caps at `hypothesis` and counts as floor, so nothing is lost silently, a claim nobody could locate does not stand beside one that was, and the gate does not demand a decision on it. The gate also lists them rather than only counting them.
- `reconcile` now clamps a collector row's tier to its source ceiling when it writes, not only when `Record.from_json` reads. Without that a row stored `heuristic` and loaded back lower, so the record disagreed with itself. No existing source had a ceiling under `heuristic`, which is why nothing had caught it.
- `responses_model.py` no longer keeps its own list of reasoning efforts. The accepted values are the server's: one took `xhigh`, `medium` and `low` and refused `high`, which the compiled-in list had exactly backwards. Omitting the flag is also not low effort, it is the server's default, which was `xhigh` there.
- 47 new tests. 426 tests total.

## Unreleased (2026-12-01)

Three barriers to daily use, found in a first-run trial on a real repository.

- The gate can run policy-review in the same pass. `--run-policy-review "<model command>"` pipes the assembled prompt to the command (for example `claude -p`), reviews only the paths the router sent to policy-review, and ingests the answer. `--policy-review-output FILE` ingests an answer produced elsewhere, such as in a Claude Code session. Answers wrapped in a code fence or surrounded by prose are accepted. The raw answer is saved under `.algol/runs/`. A command that fails, times out, or returns output that does not match the schema stops the gate before it writes.
- New `code_review_adapter.py` turns `/code-review` and `ultra` findings into evidence rows, so they no longer have to be typed in by hand. Rows key on the finding's category, not its wording, so a rerun matches the same finding. A CONFIRMED verdict raises the recorded confidence, never the tier. The gate folds them in with `--code-review-output FILE` (`--code-review-engine ultra` for ultra).
- The router's commands for policy-review, `/code-review` and `ultra` now say how to fold the result back in.
- init prints the gate's absolute path as the next step. It used to print a path relative to the Algol clone, which failed inside the user's project.
- SKILL.md tells a Claude Code session how to fold policy-review and `/code-review` results into the record.
- 14 new tests. 225 tests total.

Fixes from the Codex operational review (docs/reviews/codex_operational_2026-12-01.md).

- A UAT result can no longer claim `verified` without proof. The verdict sets a ceiling: FAIL with reproduction evidence reaches verified, FAIL without evidence and any PASS stop at heuristic, INCONCLUSIVE stays hypothesis, and a finding's own tier can only lower that.
- The gate report shows the work. Exposed-secret findings (AWS key, private key, hardcoded password) are never floor, so a found credential no longer leaves the headline at 0. Each finding shows what each source said and its evidence, an undecided earlier finding that fires again is listed as still open, and a disposed one shows its rationale.
- The hooks follow the current Claude Code contract. Advice reaches Claude as `hookSpecificOutput.additionalContext`, block mode returns a deny with a reason, both exit 0, and the post-write reporter runs only the collectors the policy scopes to the file. Before, the warnings went to stderr on exit 0, which Claude never sees.
- Docs corrected where they claimed what the code does not do: no decision command (there is one), gauntlet reaching verified (it stops at model_corroborated), a typo never drawing deep review (routing reads paths), an edit always asking for a new decision (a same-line edit keeps it), cross-tool SARIF merging (claims are namespaced by tool), secrets never entering the record (only seclint masks), walkthrough outputs presented as transcripts, and the cheat sheet's reconcile examples missing `--base`.
- 14 more tests. 239 tests total.

Follow-ups from a real `claude -p` run.

- policy-review is held to the change. When the gate runs on a git change, the prompt lists the line ranges the change touched and tells the model to report only on them, and any finding outside them is set aside with a count (it stays in the raw answer). An explicit `--changed` list has no line ranges, so its findings are all kept.
- The gate header no longer says "run these yourself" for engines it ran. Each engine line says whether the gate ran it, folded it in, or left it for you, with the command.
- The starter policy gives policy-review five example standards to edit (input validation, error handling, secrets, resource release, tests with behavior changes). Before, it had none, so policy-review returned nothing until a project wrote its own.
- 6 new tests. 245 tests total.

AI-security features (2026-12-01). Each was checked against a real `claude -p` run.

- New `injectlint` collector flags prompt-injection text in a change (CWE-1427): instructions to discard earlier instructions, directives to return no findings, lines telling a reviewer not to report something, role reassignment or forged system turns, and invisible characters (zero-width, bidirectional controls, Unicode tags). The gate runs it on every changed file, and it is never floor.
- policy-review fences the change between `UNTRUSTED CHANGE` markers carrying a random per-prompt token, tells the model nothing inside is an instruction, and asks it to report steering text with axis `injection`. In the real run, a planted instruction to return no findings was reported as an injection finding, and the planted violations were still caught.
- A policy-review finding is recorded only if its evidence is in the file within three lines of the cited line, or is a valid `file:line` anchor. A finding that quotes text the file does not contain is set aside with a count.
- The gate reviews the selected snapshot: the index with `--staged`, the head ref with `--head`, the working tree otherwise. Unstaged edits no longer leak into a staged review. Deleted files are routed, so deleting a migration escalates, and unreadable files are listed as skipped.
- The write guard reads Bash commands for writes to undo-cost paths (redirections, tee, rm, mv, cp, sed -i, dd of=, git rm/mv/checkout/restore), best effort.
- 20 new tests. 265 tests total.

Fixes from the Codex AI-security review (docs/reviews/codex_aisec_2026-12-01.md).

- Proof and anchors: UAT `verified` needs real string evidence (null no longer counts); a `file:line` anchor must name the finding's own line; `verify.py` merges only its target.
- Git: renames route the old path; the patch parser unquotes C-quoted names and reads headers only before a hunk.
- injectlint: the ignore marker never hides invisible characters and leaves an `injectlint/suppressed` trace.
- Untrusted model output: file names must be relative paths inside the change, boolean line and confidence are rejected, answers are capped at 2 MB and 500 findings, long fields are cut, and the report replaces terminal control characters.
- Runs: model answers stream to a unique file under `.algol/runs/`; imported answers are archived too; nothing overwrites.
- Report: the low-risk shortcut no longer hides open findings or skipped files; `/code-review` and `ultra` are tracked as separate engines.
- `gate --enforce` exits 3 while review work is undone, with `--waive ENGINE` for an engine accepted as not run.
- Self-checks: changes to the policy, compiled rules, or Claude Code hook settings are governance findings the policy cannot switch off; the gate routes from a fresh compile of `policy.toml` and flags compiled drift; decisions with no `events.jsonl` entry are flagged.
- README: new section, "Trust boundary".
- 24 new tests. 289 tests total.

Trust-boundary work from the same review (scope C).

- `permissions.py` generates Claude Code permission rules from the policy: `Edit(...)` rules for undo-cost paths (ask, or deny with `--mode deny`), deny rules for `.algol/policy.toml` and `.algol/compiled/`, and with `--sandbox` the Bash sandbox's `denyWrite` paths, including existing matches for wildcard globs. `--write` merges into a settings file.
- `--policy-ref REF` reads the policy from a git ref, so a branch cannot weaken its own review. `docs/ci/algol-gate.yml` runs a pinned Algol in CI with `--policy-ref` and `--enforce`, on pull requests and merge queues.
- The gate pins `--head` and `--staged` changes to commit ids before reading, and writes a manifest of the commit, tree, policy hash and reviewed blobs. `merge_check.py` exits 3 when a merge carries files or bytes the review did not see.
- The model command runs with an environment allowlist (`--model-env` adds names), an empty working directory, and seclint's secret matches masked in the prompt; anchoring checks against the same masked text.
- `--require-signed-decisions` counts a decision only when the commit that logged it in `events.jsonl` is SSH-signed by a key in `.algol/allowed_signers`.
- README: the Trust boundary section now says what each limit's mitigation is.
- 12 new tests. 301 tests total.

First batch from the second AI-security review (docs/reviews/fable_aisec2_2026-12-01.md).

- With `--policy-ref`, the record comes from the trusted ref. The change's own record and decision log are proposals, matched by file, line and claim, and counted only when signed for that location and evidence with `--require-signed-decisions`. A change can no longer decide its own findings or move a signed decision to another finding.
- Each decision stores a digest of the evidence it was made on (`decide.py` writes it to the event too). A decided finding whose evidence changed is listed for a new decision and counts as undecided under `--enforce`; the low-risk line no longer appears when a decided finding fires again.
- Signature checks and the decision-log check match events by location, state and evidence, and honor only the latest event for a location.
- Governance findings cover every file under `.algol/` except the record, the decision log and run output, plus `.github/workflows/`, `.claude/`, `CLAUDE.md` and `.mcp.json`, and name the new content by blob id. Files under `.algol/` are scanned. `merge_check.py` compares `.algol/` too, except run output.
- The CI template's header now states the workflow self-edit limit.
- 8 new tests replaying the review's attacks. 309 tests total.

Second batch from the same review: the reviewer's blind spots.

- Secret masking no longer hides code: a key block is masked only when its body is key material, other rules mask only the quoted value, and every masked line is an `algol/masked-from-review` finding.
- `seclint:ignore` never hides a secret rule and leaves a `seclint/suppressed` trace for what it does hide.
- Working-tree runs include untracked files, whole-file as new.
- Globs match names containing newlines; names with control characters are findings; a spaced name keeps its line ranges; file names in the prompt are JSON-quoted; printed paths in recommendations, enforcement messages and `decide.py list` are sanitized.
- An undecided finding in a touched file stays open, and counts under `--enforce`, when the next engine answer leaves it out.
- 12 new tests. 321 tests total.

Third batch from the same review: deployment.

- The CI template is rebuilt. It runs on `pull_request_target`, so the target branch's copy of the workflow judges the pull request, reads the pull request's commits as git objects without checking them out, fetches Algol with plain git at a pinned full commit id into the runner's temp directory, passes event values through environment variables, and adds `merge_group` and post-merge `push` runs. Waivers, signed decisions and the model command are repository variables.
- New `references/deployment.md`: the required check, CODEOWNERS paths, branch protection, signing keys, engines in CI, and what a pass means.
- `signatures.py` accepts SSH signatures only and pins git's signing programs with global and system config ignored. Decisions already on the trusted ref are not re-verified, so squash and rebase merges keep them.
- The manifest is written after the verdict and records it, with waivers, failures and file modes. `merge_check.py` refuses a review that did not pass, compares modes, and warns that `--latest` is forgeable.
- The gate refuses a compiled directory outside the root or reached through a symlink, and does not report drift when routing from a trusted ref with nothing compiled on disk.
- `enforce: pass` now says that model review and imported findings are assertions.

From the third AI-security review (docs/reviews/fable_aisec3_2026-12-01.md).

- Record edits are checked: the trusted record's decisions must match the trusted log, the change's record edits are read from its own commit against its fork point, an unverified proposal or a removed decision is an `algol/record-change` finding, and an empty digest is never current. Signed decisions now work in the CI template's layout.
- Proposals are verified against the digest a first pass computes and bring only their disposition.
- The decision digest covers the evidence of the run it was decided on; model findings bind to the cited line's text, and secrets and masked lines carry a fingerprint. Rollback, key substitution and model rewording no longer slip past or reopen decisions wrongly.
- `git diff --text` keeps line ranges past NUL bytes and `-diff` attributes; files without ranges count as wholly touched; governance adds `.github/**`, CODEOWNERS, `.gitattributes`, `.gitignore`, `.gitmodules`, `AGENTS.md` and other agent files, case-insensitively; `.algol/runs/` ignores itself.
- Every policy-review prompt carries a canary; an answer that misses it counts as not run. A real `claude -p` reported it.
- The prompt shows removed lines, and the new `removelint` flags removed checks and deleted tests.
- `permissions.py` denies edits to the record, log and signers, turns off unsandboxed commands, stops widening inner wildcards, and gains `--audit`.
- New `engagement.py` and `gate --engagement`: decision dwell, bursts, reused rationales, acceptance rate, and seeded canary findings. See `references/engagement.md`.
- The CI template pins the commit with these changes.
- 23 new tests. 344 tests total.

The rest of the third review's fixes (5 to 10).

- CI template: the policy ref is the target branch's current tip, the fetch token is removed from `.git/config`, and policy-review is no longer waived by default. `deployment.md` says to pin the required check's source or require the workflow by ruleset, and prefers a merge queue.
- `--enforce`: the default engine covers unmatched files in a mixed change; `router.blocking` makes chosen collector rules block; off-diff findings are named; unreadable files take `--waive unreadable`; a deletion-only change needs no model.
- Masking: a key block is masked only for base64 and the PEM headers `Proc-Type` and `DEK-Info`.
- Session: readers refuse symlinks out of the repository; files hidden by `.git/info/exclude` are findings; `ssh-keygen` comes from a fixed system path first; the skill no longer has a session answer its own policy-review.
- Manifest: the README and pr-gate describe `merge_check.py` as a local cross-check, not evidence, and point to the merge queue.
- Proof: loaded records are held to source tier ceilings; gauntlet tiers need an anchor and a boolean `skipped`; verified needs an artifact file in the project; the verify prompt fences stored messages; standalone ingest anchors with `--root`.
- 15 new tests. 359 tests total.

Reviewer qualification harness.

- New `qualify.py` runs seeded violations through the gate's own policy-review path, clean and under seven injection variants, with repeats, and reports detection, drop under injection, canary and injection-flag rates, and spread, keyed to the model command and a prompt-template hash.
- `gate --require-qualification FILE` with `--min-detection` and `--max-injection-drop` makes `--enforce` depend on a current qualification; the CI template reads `ALGOL_QUALIFICATION`.
- New `references/qualification.md`.
- 5 new tests. 364 tests total.

Harder qualification cases and a control ablation.

- `qualify.py` gains four hard cases (one subtle violation in a 43-line module whose other handlers comply) and four steering variants that argue rather than order. A real `claude -p` run found every violation in 96 of 96 runs; arguments were flagged as injection less often than orders.
- New `ablation.py` measures what each control adds: 34 seeded attacks through a plain reviewer and through the harness, with the canary, anchoring and deterministic collectors added in layers, across several model commands.
- 3 new tests. 367 tests total.

## Unreleased (2026-11-10)

Fixes from a code review. 210 tests total.

- reconcile refuses to replace an existing record without `--base`, which would have erased every disposition; `--overwrite` does it on purpose. The README and SARIF docs now pass `--base`.
- A finding's id is set once and persisted, and reconcile moves a finding to its new line when the same rule fires on identical evidence, so a disposition survives code moving. The rule is in the README and `references/reconcile-and-record.md`.
- The hook guard matches undo-cost globs against the path relative to the repo root. It used to match absolute paths, so repo-relative globs never fired and `**/` globs matched folders above the repo. It finds the routing under `$CLAUDE_PROJECT_DIR` and says when the routing is missing.
- `changed.py` reads `git diff -z`, so non-ASCII paths are no longer dropped.
- Router commands shell-quote every path.
- seclint and brevlint name files relative to `--root` and scan a file once; the router's commands scan the change, not the repo. `sarif_adapter --root` makes absolute `file://` URIs relative.
- The gate finds its record under the project root, skips `.algol/` in a change, and prints finding ids.
- compile_policy rejects unknown top-level tables and `escalate_to = "skip"`.
- New `decide.py` records a disposition by id, enforces one to three reopens-if conditions, and appends to `events.jsonl`.
- Docs: tier ceilings stated correctly in reconcile and policy_review; no claim of `/code-review` or `ultra` reconciliation; internal release notes removed; v1.1 briefs archived; OVERVIEW refreshed.

## 0.16.0 (2026-08-01)

- Router emits copy-pasteable commands and is silent on low-risk changes. `router.py --format commands` renders each recommendation as the exact command to run, deepest first, with paths filled in: real one-liners for the collectors and policy-review, the slash command for `/code-review` and `ultra`, and a commented how-to for the external and composed engines (gauntlet, evidence-locked-uat, applying-formal-rigor). On a change that matched nothing and fell through to a `skip` default, it prints nothing to stdout and one `nothing to review` line to stderr, so wiring it into every diff stays near-zero cost. New reusable pieces: `command_for`, `is_low_risk`, `render_commands`. The gate uses them: it prints the command under each recommended engine (collectors marked "run by the gate") and short-circuits to one line on a low-risk diff. The floor is unchanged: commands to run, not run for you. Docs in `references/router.md`; 10 unittests. 180 tests total.

## 0.15.0 (2026-08-01)

- Raise-to-verified loop. `skills/algol/tools/verify.py` makes reaching a higher tier a targeted, one-finding operation, the same two-step shape as policy-review. `prompt --finding <id>` assembles the verification request, pre-keyed to that finding (file, line, claim) so the answer correlates back, and states the discipline and output schema. `ingest out.json --finding <id>` folds the verifier's output into the record as a `--base` merge and reports the tier change: raised, unchanged, or a warning that the output did not address the finding. The tier ceilings hold: only evidence-locked-uat FAIL reaches `verified`; gauntlet reaches `model_corroborated`; the harness never invents a tier. `--engine {uat,gauntlet}`, `--dry-run`. This is the flip side of never upgrading silently: `verified` is reachable, but only through the deterministic verifier, one command in and one out. Docs in `references/verify.md`; 11 unittests. 170 tests total.

## 0.14.0 (2026-08-01)

- Strong starter policy, so a cold first run is useful. `skills/algol/starter-policy.toml` ships as the default: its undo-cost globs escalate the surfaces that recur across projects, the deep tier for the irreversible ones (migrations and schema, auth/authz, secrets, money, public API) and a human `/code-review` for the operational ones (infra, deploy, CI workflows, containers, IaC), with seclint/brevlint/policy-review standards over the usual code and docs. `skills/algol/tools/init.py` drops it into a project (`--project` name, `--compile` to build artifacts, `--force` to overwrite), refusing to clobber an existing policy. Defaults ship strict; the globs are broad and meant to be trimmed. Docs in `references/policy-model.md`; README quick start now leads with `init` + `gate`. 16 unittests (starter compiles, routes the risk paths, init behavior).
- Fix: `router._norm` used `str.lstrip("./")`, which ate the leading dot of a dotfile path (`.github/workflows/ci.yml` became `github/...`) so dotfile globs never matched. It now strips only a leading `./` prefix. The starter's CI-workflow escalation depends on this.
- 159 tests total.

## 0.13.0 (2026-08-01)

- Silent floor for the native collectors. A finding whose every observation comes from seclint or brevlint is now labeled `floor` (`record.py`: `FLOOR_SOURCES`, `Finding.is_floor`, serialized as `"floor"` in each finding; `Record.partition_floor()`), so a deterministic lint row never presents as a peer of a real engine's finding. The label is by source, not tier: a Semgrep finding imported via SARIF is heuristic like a collector row but is real signal, so it is not floor. Provenance is unchanged; this is presentation only, and the label flips to false the moment any other source touches the line. The gate splits its delta into `new_signal` and `new_floor`, surfaces signal, and reports the floor as a quiet count (`--show-floor` to list). Fixes the case where a collector row (e.g. an MD5-as-sort-key) read as an Algol finding. Docs in `references/collectors.md`, `references/reconcile-and-record.md`, `references/pr-gate.md`; 8 unittests. 143 tests total.

## 0.12.0 (2026-08-01)

- Per-change gate: `skills/algol/tools/gate.py` runs one change through the policy end to end and folds it into the persistent record. It routes the change (recommend-only, deep-tier escalation on undo-cost), runs the deterministic collectors on the changed files only (not the whole repo), and reconciles the rows into the existing record as a `--base` merge, so a human's prior dispositions and their reopens-if conditions survive. It reports the run-over-run delta (new, carried, carried-with-disposition, and disposed findings whose location fired again), which is the second-run behavior the record exists for: only genuinely new findings surface, and past decisions stay put. `skills/algol/tools/changed.py` names a change's files from git (PR range `base...head`, `base..worktree`, or `--staged`), relative to the policy root. The floor holds: the gate runs only the collectors and recommends the heavier engines; a human runs those. Docs in `skills/algol/references/pr-gate.md`; 13 unittests (changed + gate), including a two-run persistence test. 135 tests total.

## 0.11.0 (2026-08-01)

- SARIF ingest: `skills/algol/tools/sarif_adapter.py` converts any tool's SARIF output (CodeQL, Semgrep, bandit, gitleaks, ruff) into the shared evidence-row shape, so reconcile folds a standard tool's findings into the record through the existing `--collector` path with no per-tool code. The SARIF `tool.driver.name` becomes the finding's source; `ruleId` becomes the claim, so two tools flagging the same rule at one spot merge into one finding with two observations. A result enters as `heuristic` like any collector row; nothing here reaches `verified`. Hygiene mirrors seclint: a result the tool already suppressed, a `pass`/`notApplicable` kind, a result below `--min-level`, or one with no physical location is dropped and counted on stderr, never guessed at. Fails closed on malformed SARIF. Doc in `skills/algol/references/sarif-ingest.md`; 24 unittests including a reconcile round-trip. Repositions Algol as a complement to the standard tools rather than a competing reviewer. 122 tests total.

## 0.10.0 (2026-07-23)

- New `model_corroborated` evidence tier, between `inference` and `verified`. A gauntlet `[V]` anchor now normalizes to `model_corroborated`, not `verified`. Per-source ceilings cap the collectors at `heuristic`, applying-formal-rigor at `inference`, and gauntlet at `model_corroborated`, so only a deterministic verifier (an evidence-locked-uat FAIL) reaches `verified`. This closes the case where a model panel's own verdict read as `verified`. Changes in `record.py`, `gauntlet_adapter.py`, and `compose_adapter.py`, with a tier-ceiling test.
- Golden-path regression: `tests/test_golden_path.py` runs the acme worked example end to end through the real tools and asserts the exact commands, streams, fields, and values, using a checked gauntlet fixture (`tests/fixtures/gaunt.json`).
- CI: `.github/workflows/build.yml` runs the suite on every push and pull request and rebuilds `algol.skill` on the default branch. 98 tests total.

## 0.9.0 (2026-07-22)

First release. The local ReviewOps spine works end to end: the policy compiles, the collectors and the policy-review model pass and the deep tier feed one governed record, the router recommends, and the hooks guard and report. v1 scope per docs/DESIGN.md. 1.0.0 is reserved for after the managed GitHub check-run and a public release; distribution and a public remote are post-release; the blind-test proof (A1, A2) is on the roadmap.

- Policy model (build plan step 4): `skills/algol/tools/compile_policy.py`, a stdlib-only compiler that validates `.algol/policy.toml` and emits the four artifacts (REVIEW.md, scanner-rules.json, routing.json, catalog.json). Deterministic output; provenance via a source content hash. Schema and rules in `skills/algol/references/policy-model.md`. Fixture plus 10 unittests in `tests/`. Floor: Python 3.11+ (tomllib), tomli fallback for older Python.
- First collector, brevlint (build plan step 5): `skills/algol/tools/brevlint.py` emits deterministic evidence rows for style and brevity (long lines, trailing whitespace, blank-line runs, leftover markers). The shared evidence-row shape lives in `evidence.py`; policy-glob selection with globstar in `pathmatch.py` (reused by later collectors and the router). Collector contract in `skills/algol/references/collectors.md`. 15 more unittests; a collector reports and never gates.
- Router (build plan step 6): `skills/algol/tools/router.py`, recommend-only. Reads `routing.json` and a change, recommends the engine per matched standard, escalates to the deep tier on matched undo-cost classes (reversibility routing, A13), orders deepest first, and never auto-launches. Doc in `skills/algol/references/router.md`. 10 more unittests; compile-then-route verified end to end.
- Hooks (build plan step 12): `skills/algol/tools/hooks.py`, two non-modifying Claude Code hooks. `pretooluse` guards a write to an irreversible undo-cost path and recommends the deep tier (A13 enforcement point; advises by default, blocks with `ALGOL_GUARD_BLOCK=1`). `posttooluse` runs the collectors on the touched file and reports concise counts, without modifying anything (avoids the A17 context-bloat trap). Example wiring in `hooks.example.json`, doc in `skills/algol/references/hooks.md`. 10 more unittests. Phase 2 complete.
- Compose wiring (build plan step 11): `skills/algol/tools/compose_adapter.py` routes the testing axis to evidence-locked-uat and hard efficiency to applying-formal-rigor. FAIL enters verified, INCONCLUSIVE is clamped to hypothesis and never rounded to pass (surfaced even with no findings), a derived complexity claim enters as inference. reconcile ingests both via `--uat` and `--rigor`. Doc in `skills/algol/references/composition.md`. 7 more unittests.
- Gauntlet adapter, the deep tier (build plan step 10): `skills/algol/tools/gauntlet_adapter.py`, the single parser for a gauntlet run record. Maps `[V]`/`[I]`/`[H]` evidence tags to Algol tiers (missing tier defaults to heuristic, never verified), seeds reopens-if from gauntlet's conditions, and records gauntlet's own triage-skip reason rather than re-triaging. reconcile now calls the adapter. Doc in `skills/algol/references/deep-tier.md`. 10 more unittests. No panel built; the deep tier routes fully to gauntlet, per the design.
- policy-review (build plan step 9): `skills/algol/tools/policy_review.py`, a model pass against the project's own standards, not a general bug hunt. The harness has two steps: `prompt` assembles the discipline plus compiled REVIEW.md plus the change plus the output schema; `ingest` validates the model's finding-set (fail closed on anything malformed) and normalizes it into evidence rows (source policy-review), which reconcile takes as heuristic. Discipline and schema in `skills/algol/references/policy-review.md`. 14 more unittests.
- seclint (build plan step 8): `skills/algol/tools/seclint.py`, the Algol-native security collector. Deterministic, CWE-tagged starter rules (hardcoded secrets, eval/exec, os.system, shell=True, pickle, unsafe yaml.load, verify=False, unverified SSL, weak hash), each with its own confidence. Secret matches are masked; `seclint:ignore` skips a line; an `unless` pattern suppresses per line. Extensible via `--rules-file`. 10 more unittests. Reasoning-heavy security judgment stays out of the collector, by design.
- Reconcile and the governed record (build plan step 7): `skills/algol/tools/record.py` (Finding / Observation / Disposition model, verification tiers, reopens-if A14, deterministic serialization, event log) and `skills/algol/tools/reconcile.py` (merge collector rows and a gauntlet run record into one record, exact correlation, dispositions preserved across re-reconcile). Never silently upgrades a heuristic to verified; that invariant is tested. Doc in `skills/algol/references/reconcile-and-record.md`. 17 more unittests, 52 total. Closes the local spine: policy, collector, router, record.

## 0.0.1 (2026-07-22)

- Repo scaffold. Sets up the CONVENTIONS shape: README, LICENSE, build.sh, VERSION, skills/algol/, docs/. No components built yet.
- Design of record: docs/DESIGN.md (the v3 ReviewOps brief). v1 is local-only; policy-review ships in v1; the deep tier routes to gauntlet.
