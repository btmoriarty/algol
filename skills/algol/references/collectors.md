# Evidence collectors

A collector reviews nothing and gates nothing. It walks the files it is given
and emits deterministic structured evidence that reconcile later folds into the
record. seclint and brevlint are the two Algol-native collectors; both speak the
same evidence-row shape so reconcile parses one thing.

## The evidence row

Defined once in `skills/algol/tools/evidence.py` (`EvidenceRow`):

| field | meaning |
|-------|---------|
| rule_id | the rule that fired, namespaced, e.g. `brevlint/long-line` |
| file | path as given to the collector |
| line | 1-based line number |
| col | 1-based column (default 1) |
| standard | the policy axis this maps to, e.g. `brevity` |
| confidence | 0.0 to 1.0; a deterministic mechanical match is 1.0 |
| evidence | the matched text, trimmed |
| message | a human-readable statement of what was found |

`rows_to_json` serializes a list of rows deterministically: sorted by
(file, line, col, rule_id), sorted keys, trailing newline. Same input, same
bytes. The `confidence` field records how sure the source is.
It does not set the tier: reconcile assigns each source's tier, and a collector
row always enters as heuristic.

## Path selection

Collectors select files from the compiled `scanner-rules.json` (the compiler's
per-collector globs) via `skills/algol/tools/pathmatch.py`, which gives policy
globs their intuitive meaning: `docs/**` is everything under docs, `**/*.py` is
every .py at any depth including the root. The router will reuse the same
matcher, so a path means the same thing to policy, collectors, and routing.

## brevlint

`skills/algol/tools/brevlint.py`. Style and brevity. Starter rule set, meant to
grow: long lines (over a configurable max), trailing whitespace, runs of three
or more blank lines, and leftover TODO / FIXME / XXX markers. Maps rows to the
axis passed in (default `brevity`).

```
python skills/algol/tools/brevlint.py FILE [FILE ...] [--max-line 100]
python skills/algol/tools/brevlint.py --rules .algol/compiled/scanner-rules.json --root .
```

`FILE` arguments scan only those files; `--rules` scans every file the
compiled policy's globs match under `--root`, so use it for a whole-repo pass,
not for a change. Rows name each file relative to `--root`, the same key the
gate and the record use, and a file named twice is scanned once.

Exit code is 0 whether or not rows are emitted. A collector reports; it does not
gate. That decision belongs to the router and the record.

## seclint

`skills/algol/tools/seclint.py`. Security, the Algol-native axis. A deterministic
collector emitting evidence rows, each tagged with a CWE. Starter rule set drawn
from the CWE Top 25 and OWASP material, meant to grow: hardcoded secrets, dynamic
code execution, shell calls, unsafe deserialization (pickle, unsafe yaml.load),
disabled TLS verification, and weak hashing. Each rule carries its own
confidence, the collector's view of how likely the match is a real problem;
reconcile still enters every row as heuristic.

Two hygiene features. Matches for seclint's secret rules are masked, so those
matches never land in the record. Other sources keep their evidence as given: a
brevlint long-line row or an imported SARIF result can still carry a secret
verbatim. A line carrying `seclint:ignore` is skipped, the
framework-false-positive escape hatch. A rule may also carry an `unless` pattern
that suppresses it on the same line (how `yaml.load` is cleared when a safe
loader is named).

```
python skills/algol/tools/seclint.py FILE [FILE ...]
python skills/algol/tools/seclint.py --rules .algol/compiled/scanner-rules.json --root .
python skills/algol/tools/seclint.py FILE --rules-file extra-rules.json
```

The reasoning-heavy security judgment (business-logic flaws, missing controls,
attack-path chaining) is not in the collector. It routes to a model pass, so the
collector never claims a verdict it cannot derive.

A line carrying `seclint:ignore` skips seclint's pattern rules, except the
secret rules (AWS key, private key, hardcoded password), which the marker never
hides. Wherever the marker hides a match, it leaves a low-confidence
`seclint/suppressed` row.

## injectlint

`tools/injectlint.py` flags text in a change that is aimed at a model instead
of a person (CWE-1427): an instruction to discard earlier instructions, a
directive to return no findings, a line telling a reviewer or model not to
report something, an attempt to reassign the model's role or forge a system
turn, and characters a reader cannot see (zero-width characters, bidirectional
controls, the Unicode tag block). Invisible characters are shown as code
points in the evidence. A line carrying `injectlint:ignore` skips the pattern
rules, but the marker is written by whoever wrote the line, so it never hides
invisible characters and it leaves a low-confidence `injectlint/suppressed`
finding wherever it hid a match.

The gate runs it on every readable changed file, whatever the policy's
collector scope, because injected text can sit in any file a model reads. It is
not part of the floor: a prompt-injection attempt in a change under AI review is
something a person should see.

## removelint

`tools/removelint.py` reads what a change removes, the old side of the diff and
deleted files, and flags removed authorization checks, validations and error
paths, assertions, and deleted test files. Reviewers look at what a change
adds; an agent can weaken a system by deleting. It is not part of the floor.

## The floor

seclint and brevlint are the review floor: cheap, deterministic, deliberately
weak, and meant to grow. A finding whose every observation comes from a native
collector is labeled `floor` in the record (`record.py`, `FLOOR_SOURCES`), and
consumers keep it out of the way of a real engine's finding rather than showing
a lint nit as a peer. The gate reports floor findings as a quiet count, not in
the signal list. The label is by source, not tier: a Semgrep finding imported
via SARIF is heuristic like a collector row, but it is real signal, so it is not
floor. Provenance is never dropped, the finding is only demoted in presentation;
once a real engine reports the same claim at that location, the finding stops
being floor. Exposed-secret rules (AWS key, private key, hardcoded password) are
never floor.
