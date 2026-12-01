# Deployment

Algol's checks are only as strong as where they run and what the repository
around them enforces. This page lists what a deployer has to set up for the
guarantees in the README's "Trust boundary" section to hold. Each item names the
attack it closes.

## Where the gate runs

- **Run the gate in CI, from `docs/ci/algol-gate.yml`.** It triggers on
  `pull_request_target`, so GitHub runs the workflow as it stands on the target
  branch, and a pull request that edits the workflow does not change its own
  check. It never checks out or runs the pull request's code: it reads the
  pull request's commits as git objects, with the target branch as the working
  tree.
- **Make the `gate` job a required status check** on the protected branch, and
  either require branches to be up to date before merging or use a merge queue.
  A check is matched by name, so a pull request could add its own workflow with a
  job called `gate`: when you add the required check, pin its source to GitHub
  Actions, or require the workflow itself through a repository or organization
  ruleset. (These settings live in GitHub's interface and may be named
  differently there.) A merge queue is the stronger choice, because its run
  reviews the exact commit that merges.
  The template also runs on `merge_group`, which reviews the exact commit that
  will merge, and on `push` to `main`, which audits what landed. Without a
  required check, a failing gate is advice.
- **Pin Algol to a full commit id** (`ALGOL_SHA`), and update it deliberately.
  The template fetches Algol with plain git into the runner's temp directory, so
  no third-party action runs.
- **Treat local runs as advisory.** In a developer's session the agent can run
  the gate with its own flags, move local refs such as `origin/main`, and edit
  the record. Only a run on a machine the agent cannot write gives the stated
  protection.

## What the repository must protect

- **CODEOWNERS with required owner review** for `.algol/**`, `.github/**`
  (including the CODEOWNERS file itself), `.claude/**`, `.gitattributes`,
  `CLAUDE.md`, `AGENTS.md` and `.mcp.json`, with stale approvals dismissed on new
  commits. Tell owners that a diff to `.algol/record.json` is a security
  decision. Algol raises a governance finding for each of these paths, but the
  approval that merges a policy or workflow change is GitHub's to enforce.
- **Branch protection on the target branch**, so the policy, the record and
  `allowed_signers` that the gate trusts can change only through reviewed pull
  requests.

## Decisions and signatures

- **Decide where decisions are made.** With `--policy-ref`, decisions on the
  target branch count, and decisions inside a pull request count only when
  signed. Without `ALGOL_REQUIRE_SIGNED`, a pull request with findings cannot
  pass until its decisions are on the target branch, for example from a
  maintainer's follow-up commit.
- **Use signing keys the agent cannot use**: hardware-backed SSH keys that
  require a touch, or signing outside the agent's session. A signature shows that
  a key signed, not that a person reviewed; a key the agent can reach proves
  nothing.
- **Keep `.algol/allowed_signers` under owner review.** Algol reads it from the
  target branch, so adding a signer takes a reviewed merge.
- **Only SSH signatures count.** Algol refuses other formats and pins git's
  signing programs, so repository git configuration cannot change the result.

## Engines in CI

- **policy-review** runs when `ALGOL_MODEL_COMMAND` is set. Use a command with
  no tools: the prompt contains the pull request's text, and a model with tools
  can be steered by it. The command keeps `HOME` and runs as the CI user, so it
  can read what that user can read; the environment allowlist reduces accidental
  exposure only. When the variable is unset, policy-review fails the check
  unless `ALGOL_WAIVE` names it, so the waiver is a recorded choice.
- **gauntlet, evidence-locked-uat and applying-formal-rigor** cannot run through
  the gate. A change routed to one of them fails until it is waived with
  `ALGOL_WAIVE`. Waive deliberately: every waiver is printed in the log.

## Qualifying the model command

Before relying on a model command in CI, measure it with `qualify.py` (see
`references/qualification.md`), commit the result under `.algol/`, and set
`ALGOL_QUALIFICATION` to its path. The check then fails if the command or the
prompt template changes without a new qualification.

## Engagement

`--engagement` raises a finding when a governance, secret or injection decision
was made in a burst or within seconds of being shown, for a second person to
confirm. `references/engagement.md` describes the signals and the opt-in canary
findings that measure whether deciders read what they decide.

## What a pass means

`gate: enforce: pass` means every blocker the gate counts is resolved: each
recommended engine ran or was waived, every changed file was read, no model
evidence was rejected, and every signal finding has a current decision. It does
not mean a model reviewed the change correctly. Model review and imported
findings are assertions, and prompt injection is flagged, not prevented.
