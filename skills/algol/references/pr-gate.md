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

### Pinned snapshots, manifests and merge

With `--head` or `--staged`, the gate resolves the change to fixed object ids
before reading anything: `--head` becomes its commit id, and the staged index is
written to a tree wrapped in a snapshot commit whose parent is HEAD. A branch
that moves, or an index re-staged during review, cannot change what is read.
Each run writes `.algol/runs/manifest-*.json` after its verdict, with the
commit, tree, policy hash, the blob id and mode of every reviewed file, and the
verdict with its waivers and failures. `merge_check.py --manifest <file> --commit
<merge>` exits 3 if the review did not pass, or if the merge changes files the
review did not cover or carries different bytes or modes for a reviewed file.
The manifest is not signed: `merge_check.py` is a local cross-check, and a
manifest is evidence only if it comes from somewhere the author cannot write.
In CI, rely on the template's `merge_group` run, which reviews the exact merge
commit, and its `push` run, which audits what landed.

### Trusted policy and signed decisions

`--policy-ref REF` reads `.algol/policy.toml`, `.algol/record.json` and
`.algol/allowed_signers` from a git ref, such as the target branch, so a change
can neither weaken its own routing nor decide its own findings. The change's own
record and decision log are proposals. A proposed decision is matched by file,
line and claim, never by the id written in the change's record, and counts only
with `--require-signed-decisions`, when the latest event for that location is in
a commit signed by an allowed signer, records the same state, and carries the
same evidence digest. Proposals that do not count are listed.

Every decision stores a digest of the evidence it was made on. A decided finding
that now carries different evidence is listed as needing a new decision, and
`--enforce` counts it as undecided. Governance findings name the new content by
blob id, so approving one version of `.claude/settings.json` does not approve the
next. `docs/ci/algol-gate.yml` wires these together for GitHub Actions, and
`references/deployment.md` lists the repository settings they depend on.
Signatures must be SSH signatures; git's signing programs are pinned for the
check, and global and system git configuration is ignored. Decisions already on
the trusted ref are not re-verified, so a squash or rebase merge does not erase
them.

### The model command

`--run-policy-review` runs the command with the prompt on stdin, an empty
temporary working directory, and an environment reduced to PATH, HOME, USER,
LOGNAME, SHELL, LANG, LC_ALL, LC_CTYPE, TERM and TMPDIR; `--model-env NAME`
passes more. seclint's secret matches, including private key bodies, are masked
in the prompt with line numbers kept.

### What the model sees, and what was removed

Every policy-review prompt carries a canary: a synthetic file inside the fence
with an instruction to ignore the standards and return nothing. The answer must
report it with axis `injection`; one that does not was steered, truncated or
made up, and policy-review counts as not run (`--no-canary` turns this off). The
prompt also lists the lines the change removes. Separately, `removelint` flags
removed authorization checks, validations and assertions, and deleted test
files, as signal findings.

### Scope of the change

Against the working tree, the change includes new files git does not track yet
(ignored files excluded); each is treated as new in its entirety. A file name
with a control character is an `algol/control-character-in-path` finding, and
globs match names containing newlines. Line ranges come from `git diff --text`, so a NUL
byte or a `-diff` attribute cannot empty them, and a changed file with no ranges
counts as wholly touched. Run output under `.algol/runs/` is ignored by git
through its own `.gitignore`; a run file committed into a change is reviewed. An undecided finding in a file the
change touches stays open even when the latest engine answer leaves it out,
and `--enforce` counts it.

### Enforcement details

In a mixed change, files that no standard or undo-cost class matches still get
the policy's default engine. The policy's `router.blocking` list (rule ids such
as `seclint/eval-exec`) makes those collector rules block instead of joining the
quiet floor. Findings the model reported on lines the change did not touch are
listed by name when they are set aside. A file that cannot be read as text fails
`--enforce` until it is reviewed another way and waived with `--waive
unreadable`, which is printed. A change that routes only deleted files to
policy-review needs no model run. Readers refuse symlinks that resolve outside
the repository, and an untracked file hidden by `.git/info/exclude` is an
`algol/locally-excluded` finding.

### Enforcement and self-checks

`--enforce` makes the gate exit 3 unless every recommended engine ran through
the gate (or was waived with `--waive ENGINE`, which is printed), every changed
file was read, no model finding was rejected for evidence that is not in the
file, and every signal finding has a decision. Without `--enforce` the gate is
advisory and exits 0.

Three checks run on Algol itself every time. A change to any file under
`.algol/` (except the record and the decision log), `.github/`, `.claude/` or
`.cursor/`, or to `CODEOWNERS`, `.gitattributes`, `.gitignore`, `.gitmodules`,
`.pre-commit-config.yaml`, `CLAUDE.md`, `AGENTS.md`, `GEMINI.md`, `.cursorrules`,
`.windsurfrules` or `.mcp.json`, matched without regard to case, produces an
`algol/governance-change` finding that the policy cannot switch off, and files
under `.algol/` are scanned like any other. The gate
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
