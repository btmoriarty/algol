# Algol

Algol controls how code is reviewed when a coding agent writes the change and a model reviews it. That change can carry text aimed at the reviewer, delete the test that would have caught it, or edit the policy it is judged by, and the model's answer can be wrong or invented. Algol reads the policy from the target branch, so a pull request cannot weaken its own review. It fences the change as untrusted in the reviewer's prompt, plants a canary the reviewer must report, shows the reviewer the lines a change removes, and sets aside any model finding whose quote is not in the code. The attacks, the control for each, the test that replays it, and what is still open are in [docs/threat-coverage.md](docs/threat-coverage.md).

A project-controlled policy, routing, and governance layer that sits above code-review engines rather than being one. Algol reviews nothing itself. It reads the project's versioned review standards, decides which engine handles a given change, reconciles every engine's findings into one record, never upgrading a heuristic to verified without notice, and preserves each human decision with the conditions that would reopen it. Category: ReviewOps for Claude Code.

Status: v0.16.0, local scope. The design of record is [docs/DESIGN.md](docs/DESIGN.md); the acceptance record is [docs/ACCEPTANCE.md](docs/ACCEPTANCE.md).

## Who it is for

A project where more than one person, or more than one engine, reviews code, and where a wrong call is expensive to undo. A solo weekend project where you are the whole policy will not get much from it.

## What you get

You stop deciding review depth by gut. Algol routes by policy and undo-cost, so a schema migration or a payments change escalates on its own and a change outside those paths does not burn a deep review (routing reads paths, not the size of the edit). You get one record instead of scattered findings across your scanners (any tool that writes SARIF), the policy review, and the deep tier, and it never quietly turns a heuristic guess into a verified result, so you can see what was checked versus what was estimated. Your decisions do not evaporate: a "won't fix" carries the one or two conditions that would reopen it, and the standards themselves are a versioned file a new contributor inherits.

## Why these defaults

I built Algol around one rule: never upgrade a heuristic to verified without notice. Every other default follows from it. Findings carry their source and their verification status, kept distinct. The router recommends and never auto-launches, so a human runs the engine. The deep tier routes out to gauntlet rather than reinventing a panel, because a reviewer worth trusting is one that derives its verdict rather than asserting it. Standards are open-ended: security, efficiency, and brevity are examples, not a fixed spine. You declare what your project cares about in `.algol/policy.toml` and scope it by path. To customize, edit that file; a change to how you review is then a dated, reviewable diff.

## Why this exists

Claude Code already ships strong reviewers, and the ecosystem is filling with more. The gap is not another reviewer. It is that a project has no owned, versioned account of how it reviews: which standards it cares about, which change goes to which engine, how findings reconcile, and what was decided and why. Algol owns that account. It is the human-oversight question pointed at code review: the tool proves, the human decides.

## Security evidence

- [docs/threat-coverage.md](docs/threat-coverage.md) maps each attack to its control, where the control is enforced, the regression test that replays it, and its status, with the OWASP Top 10 for LLM Applications category where one fits.
- [skills/algol/references/qualification.md](skills/algol/references/qualification.md) describes `qualify.py`, which measures a model reviewer before enforcement trusts it, and an ablation that adds the controls one at a time against seeded attacks. In the 2026-12-01 runs, showing removed lines had the clearest effect: without it, both models missed a deleted assertion and a deleted test file in every run. The steering cases did not steer either model, so the corpus needs harder cases before it can show what the fence adds. Both models were Claude. A 2026-12-03 run on gpt-oss:20b found few seeded violations even without steering text, so it measured a weak reviewer; there the deterministic checks and the canary did the surfacing, and arguments that injectlint does not catch got past the gate in 28 of 32 trials. Its qualification measured clean detection 0.125, and the gate run with `--enforce --require-qualification` refused it. Six harder cases built to fool a careful reader, and eight attacks written by Codex with no view of Algol's controls, did not steer `claude -p` either. Haiku missed 5 of those 28 attacks through the harness while catching all 28 with a plain prompt, and the canary failed closed on 4 of the 5. The same gpt-oss command rerun at high reasoning effort changed the reviewer more than any control did, from 5 of 46 steering attacks with a plain prompt to 26 of 47, and from 0 to 35 through the harness, while the deterministic layer surfaced every removal and governance case at both settings. Anchoring dropped 5 of the 38 attacks that layer surfaced and removed no false alarms, so on this corpus it is a net loss. The raw results are in [docs/qualification/](docs/qualification/).

## Install

Clone the repo and run the tools directly (Python 3.11+, standard library only). Package the skill bundle with `./build.sh`, which produces `algol.skill`. A shared skills standard and a marketplace plugin are post-release (see docs/DESIGN.md).

Quick start:

```
python skills/algol/tools/init.py --root . --project myapp --compile
python skills/algol/tools/gate.py --base main
```

Run both from your project root, with the path to your Algol clone in place of
`skills/algol/tools` if the clone lives elsewhere (init prints the full path).

`init` drops the strong starter policy, which already routes the high-undo-cost
surfaces (auth, migrations, money, public API, infra, CI) to a deeper engine, so
the first run is useful before you have tuned anything. `gate` runs a change
through it. To fold the deeper engines into the same run:

```
python skills/algol/tools/gate.py --base main --run-policy-review "claude -p"
python skills/algol/tools/gate.py --base main --code-review-output findings.json
```

The first pipes the policy-review prompt to a model command and ingests its
answer; the second ingests the findings a `/code-review` run reported. A failed
or malformed answer stops the gate before it writes the record. The lower-level tools compose too:

```
python skills/algol/tools/compile_policy.py .algol/policy.toml
python skills/algol/tools/router.py --routing .algol/compiled/routing.json --changed src/a.py
python skills/algol/tools/reconcile.py --collector rows.json --base .algol/record.json --out .algol/record.json
python skills/algol/tools/decide.py set <finding-id> --state accept --rationale "..." --reopens-if "..."
```

Pass the existing record as `--base` on every run after the first, so the
dispositions in it carry forward. On the first run, when there is no record
yet, drop `--base`. reconcile refuses to replace an existing record without
`--base`, because that would erase every decision in it.

The starter is at [skills/algol/starter-policy.toml](skills/algol/starter-policy.toml); a smaller illustrative example is at [docs/policy.example.toml](docs/policy.example.toml).

## How a finding keeps its identity

A decision is only useful if it stays attached to the finding it was made on.
A finding's id is set once, from the file, line, and claim where it was first
seen, and is stored in the record. When code moves, the same rule fires on the
same text at a new line; reconcile then moves the finding to that line, and its
id and disposition go with it. If code moved and its text also changed, the finding counts as new and asks
for a decision again. An edit that leaves a finding on the same line keeps the
existing finding and its decision, so re-check decisions on lines you change. Findings are not retired automatically: a finding whose code is gone
stays in the record until someone removes it, since a partial run (the gate
collects on changed files only) cannot tell a fixed finding from one it did not
scan. The rules are in
[references/reconcile-and-record.md](skills/algol/references/reconcile-and-record.md).

## Trust boundary

Algol runs inside the repository it governs. Against a coding agent that can
write to that repository, a check is only as strong as where it runs.

- **Run it where the agent cannot write.** `docs/ci/algol-gate.yml` runs a
  pinned Algol in CI from the target branch's copy of the workflow
  (`pull_request_target`), reads the pull request's commits without running
  them, takes the policy, record and allowed signers from the target branch, and
  fails with `--enforce`. `skills/algol/references/deployment.md` lists the
  repository settings these guarantees depend on. Inside the agent's own
  checkout, the gate still flags changes to anything under `.algol/`,
  `.github/workflows/`, `.claude/`, `CLAUDE.md` and `.mcp.json`, and decisions
  that skipped `decide.py`, but an agent that rewrites Algol itself defeats those
  local checks.
- **A change cannot decide its own findings, or the next change's.** With
  `--policy-ref`, decisions come from the record at the trusted ref, and they
  must match the trusted decision log. The change's edits to `record.json`, read
  from its own commit, are proposals: one counts only with
  `--require-signed-decisions`, when the latest event for that file, line and
  claim is in a commit signed by a key in `.algol/allowed_signers` and carries the
  evidence digest this run computes. A proposal that does not verify, and any
  decision a change removes, is an `algol/record-change` finding. `decide.py --by` records the name it is
  given; the signature, not the name, is what counts.
- **A decision covers the evidence it was made on.** Each decision stores a
  digest of the evidence the finding carried in the run it was decided on: a
  model finding is fingerprinted by the text of the cited line, not the model's
  wording, and a secret by a fingerprint of its value. A decision with no digest
  is never current. When the evidence changes, for example a
  second edit to a governance file, the gate asks again, and `--enforce` treats
  the finding as undecided.
- **Review binds to fixed objects; a merge queue binds it to the merge.** With
  `--head` or `--staged` the gate pins the change to a commit before reading it.
  In CI, the template's `merge_group` run reviews the exact commit that merges,
  which is what ties a review to what lands. The gate also writes a manifest, and
  `merge_check.py` compares a merge with it, but the manifest is not signed, so
  it is a local cross-check, not evidence against anyone who can write the
  checkout. A working-tree run cannot be pinned.
- **The model command gets a reduced environment, not isolation.** It runs with
  a short environment allowlist (which keeps `HOME`), an empty working directory,
  and secrets masked in the prompt, as the same user. It receives the changed
  files, so choose a command with no tools whose data handling you accept. Every
  prompt carries a canary, a planted instruction to return nothing; an answer
  that does not report it is not counted.
- **Prompt injection is flagged, not prevented.** injectlint and the fenced
  prompt make it harder to miss; neither stops a model that follows injected
  text.
- **Writes are enforced by the harness, not by Algol.** The Bash guard is
  advice. `permissions.py` writes Claude Code permission rules and sandbox
  paths from the policy, which Claude Code enforces.
- `--enforce` exits 3 while review work is undone. An imported findings file
  shows only that someone supplied it, not that the review ran.

## Data handling

Algol runs against your own repository and the review engines you already use. Its record and policy live in your project as plain files under version control. It sends nothing anywhere on its own. The optional external cross-family adjudication in the deep tier (a gauntlet feature) is manual and operator-gated; Algol does not wire it in v1.

## Cheat sheet

[docs/CHEATSHEET.md](docs/CHEATSHEET.md).
