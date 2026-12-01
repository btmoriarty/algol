# The per-change gate

Algol is a per-change tool, and the gate is where a change goes through it. Two
pieces: `tools/changed.py` names a change's files from git, and `tools/gate.py`
runs the change through the policy and folds the result into the persistent
record. The value shows on the second run: the findings you already decided are
still decided, and only genuinely new ones surface.

## changed.py

Lists the files in a change, as paths relative to `--root` (the directory the
policy globs are relative to, where `.algol/` lives), so they line up with the
compiled artifacts even when the repo root is a level up. Deleted files are
dropped; only existing paths are returned.

```
python skills/algol/tools/changed.py --root . --base origin/main              # base..worktree
python skills/algol/tools/changed.py --root . --base origin/main --head HEAD  # PR range base...head
python skills/algol/tools/changed.py --root . --staged                        # the staged index
```

### The snapshot under review

With `--staged`, the gate reads each file from the index; with `--head`, from
the head ref; otherwise from the working tree. The collectors, injectlint and
policy-review all read that snapshot, so unstaged edits cannot leak into a
staged review and a PR range is reviewed as committed. The summary names the
snapshot. Deleted files are routed but not scanned, so deleting a migration or
an auth module still escalates on undo-cost. A changed file that cannot be read
as text is listed as skipped instead of dropping out silently.

### Enforcement and self-checks

`--enforce` makes the gate exit 3 unless every recommended engine ran through
the gate (or was waived with `--waive ENGINE`, which is printed), every changed
file was read, no model finding was rejected for evidence that is not in the
file, and every signal finding has a decision. Without `--enforce` the gate is
advisory and exits 0.

Three checks run on Algol itself every time. A change to `.algol/policy.toml`,
`.algol/compiled/`, or `.claude/settings.json` produces an
`algol/governance-change` finding that the policy cannot switch off. The gate
compiles `policy.toml` afresh and routes from that compile; compiled artifacts
that differ produce `algol/compiled-out-of-sync`. A decision in the record
with no matching entry in `events.jsonl` produces `algol/unlogged-decision`.

## gate.py

Given a change and the compiled policy, the gate does only what Algol is allowed
to do on its own, and recommends the rest:

- **routes** the change (router): which engines it should get, deep-tier
  escalation on undo-cost. It recommends; it does not launch them.
- **collects** on the changed files only, not the whole repo, so a diff is
  cheap. Rows enter as heuristic, like any collector's.
- **reconciles** into the existing record with the collector rows as a `--base`
  merge, so prior human dispositions and their reopens-if conditions survive.

Then it reports the run-over-run delta:

- **new**: findings not in the prior record, split into:
  - **new_signal**: a real engine reported them, or a native collector found an
    exposed secret. These are what the gate surfaces, with each source's message
    and evidence. Engine output imported by a separate reconcile run is already in
    the record and shows as carried; fold policy-review and `/code-review` into the
    gate run (`--run-policy-review`, `--policy-review-output`,
    `--code-review-output`) to see them as new.
  - **new_floor**: native-collector-only findings (the silent floor). Reported as
    a quiet count, never as a peer of a signal finding; `--show-floor` lists them.
    Since the gate itself runs only the collectors, its own new findings are all
    floor; signal arrives when you run a recommended engine and reconcile it in.
- **carried**: findings already in the record, kept with their decision.
- **carried_with_disposition**: of those, the ones a human already decided; the
  decision is preserved untouched.
- **reappeared_disposed**: a decided finding whose location fired again in this
  run. The decision still stands, but the change is a reason to re-read its
  reopens-if.

The heavier engines (policy-review, `/code-review`, ultra, gauntlet) stay the
human's to run from the recommendations; their output folds back in through
reconcile like any other source. The gate prints the copy-pasteable command
under each recommended engine (collectors are marked "run by the gate", since it
ran them), and on a low-risk change (matched nothing, no findings) it collapses
to a single line. The floor holds: the tool proposes and runs only the
deterministic collectors; a human decides and runs the engines.

```
python skills/algol/tools/gate.py --base origin/main               # diff base..worktree
python skills/algol/tools/gate.py --base origin/main --head HEAD    # PR range
python skills/algol/tools/gate.py --changed src/a.py src/b.js       # explicit files
python skills/algol/tools/gate.py --base origin/main --dry-run      # preview, do not write
```

Defaults: reads `.algol/compiled/` and `<root>/.algol/record.json`, writes the
updated record back unless `--dry-run`. `--root` defaults to two levels up from
`--compiled`, and the record follows the root, so a run from a subdirectory
still merges into the project's record. `.algol/compiled` itself is looked up from
the current directory, so pass `--compiled` with the project's path when you run
from a subdirectory. Wire it as a pre-merge check so every change passes the gate and
the record is the project's running account of what was found and decided.
