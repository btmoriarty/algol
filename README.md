# Algol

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
write to that repository, its checks detect and advise; they do not enforce.

- An agent with write access can change Algol's code, the policy, the record,
  and the decision log. The gate flags changes to the policy, the compiled
  rules, and Claude Code's hook settings as governance findings, routes from a
  fresh compile of `policy.toml`, and flags decisions that did not go through
  `decide.py`. An agent that rewrites Algol itself defeats all of these. To
  enforce, run the gate from a copy of Algol and a policy the agent cannot
  write, for example in CI on the merge request.
- `decide.py --by` records the name it is given. It does not authenticate.
- The gate reviews the snapshot it is pointed at. It does not check that the
  reviewed snapshot is what merges; a merge check the agent cannot touch has to
  compare them.
- `--run-policy-review` sends the full changed files to the model command you
  name, with your environment. Choose one whose data handling you accept.
- injectlint and the fenced prompt make prompt injection harder to miss. They
  do not stop a model that chooses to follow injected text.
- The Bash guard is advice. Scripts, interpreters and shell variables get past
  it; filesystem permissions or a sandbox enforce writes.
- `--enforce` exits 3 while review work is undone. An imported findings file
  shows only that someone supplied it, not that the review ran.

## Data handling

Algol runs against your own repository and the review engines you already use. Its record and policy live in your project as plain files under version control. It sends nothing anywhere on its own. The optional external cross-family adjudication in the deep tier (a gauntlet feature) is manual and operator-gated; Algol does not wire it in v1.

## Cheat sheet

[docs/CHEATSHEET.md](docs/CHEATSHEET.md).
