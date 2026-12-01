# Reconcile and the governed record

The record is the point of Algol. reconcile fills it; a human dispositions it;
it persists on disk under version control, so what a project decided and why is
part of its history.

Tools: `skills/algol/tools/record.py` (the model) and
`skills/algol/tools/reconcile.py` (the merge).

## The model (record.py)

A Record holds Findings. A Finding is a claim at a location, carrying every
Observation that produced it and, once a human decides, a Disposition.

- Observation: source, verification tier, confidence, evidence, message. A tier
  is one of hypothesis, heuristic, inference, model_corroborated, verified,
  ordered low to high.
- Finding.status is the highest tier among its observations. This is honest
  because a tier comes from a source, never from merging: a finding is
  "verified" only when a source that verified it says so.
- Finding.floor is a derived label: true when every observation is from a native
  collector (seclint, brevlint). It is a presentation aid, not a tier, so a
  reader can keep the deterministic floor out of the way of a real engine's
  finding. It flips to false the moment any other source weighs in.
- Disposition: state (accept, suppress, defer), rationale, and reopens-if, the
  one to three conditions that would reopen the decision (A14). A disposition
  with no reopens-if is allowed but flagged by `dispositions_without_reopens`,
  because a permanent verdict by default is what the model exists to prevent.

The record serializes deterministically: findings sorted by id, sorted keys, no
wall-clock timestamp, so it diffs cleanly. An `append_event` helper writes a
separate JSONL event log, which is temporal by design and kept apart from the
diffable record.

## Recording a decision (decide.py)

`decide.py list` prints each finding's id, decision, tier, and location
(`--undecided` for the open ones); the gate prints the same ids.
`decide.py set <id>` attaches the disposition, writes the record, and appends a
timestamped `disposition` event to `events.jsonl` beside the record. It needs
one to three `--reopens-if` conditions; a decision with none is refused unless
`--no-reopens` says the permanent verdict is meant, and is then flagged.

```
python skills/algol/tools/decide.py list --undecided
python skills/algol/tools/decide.py set 3f2a9c1b --state suppress \
    --rationale "input is a constant here" \
    --reopens-if "the argument becomes user-controlled" --by alex
```

## The merge (reconcile.py)

reconcile takes the collectors' rows and, optionally, a gauntlet run record, and
folds them into one Record.

- Correlation: observations sharing (file, line, claim) are one finding. A
  collector's claim is its rule_id. Distinct claims on the same line stay
  distinct rather than being over-merged.
- Identity survives line moves. A finding's id is assigned once, from the
  location where it was first seen, and persisted in the record. When an
  observation matches no base finding at its exact location, reconcile looks for
  a base finding with the same file and claim that carries identical, non-empty
  evidence text and was not matched in place this run. If there is one, the
  finding moves to the new line and keeps its id, observations, and disposition;
  the nearest old line wins when several qualify. Code that moved and changed is a new finding: changed evidence
  does not re-anchor, so the decision is asked again. An edit that leaves the
  finding at the same file, line and claim keeps the existing finding and its
  decision.
  Evidence is whatever the source recorded: brevlint keeps the line text, while
  seclint keeps only the matched snippet, so a removed seclint hit and a new
  identical one elsewhere in the same file can share an identity. The gate
  lists any disposed finding that fires again under "re-check its reopens-if",
  so that case is shown to a human, not hidden.
- It never silently upgrades. A collector row enters as heuristic and stays
  heuristic. A gauntlet finding enters at the tier the source states; a missing
  tier defaults to heuristic, never to verified. The invariant is the point of
  the tool.
- Re-running against an existing record (`--base`) preserves the human
  dispositions and their reopens-if conditions, and de-duplicates identical
  observations, so the record persists across the repo's history instead of
  being rebuilt each run.
- A gauntlet run's verdict and conditions attach to the record under
  `deep_tier`; the conditions are the natural seed for a finding's reopens-if.

## Usage

```
python skills/algol/tools/reconcile.py \
    --collector rows-brevlint.json --collector rows-seclint.json \
    --gauntlet run-record.json --base .algol/record.json \
    --out .algol/record.json
```

## The spine

With this in place the local path runs end to end: the policy compiles, a
collector emits evidence against it, the router recommends an engine, and
reconcile folds the results into one governed record. seclint, policy-review,
and the gauntlet adapter extend the same spine.
