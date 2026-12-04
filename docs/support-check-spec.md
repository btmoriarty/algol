# Support check: reading the quote against the claim

Prior art and the differentiation decision are in `LANDSCAPE.md`, entry 2026-12-04. That entry's
decision is EXTEND EXISTING, and this spec is the design it gates.

## The problem this solves

Evidence anchoring tests whether a finding's quoted evidence is present in the change. It is a
substring test with a three-line window, and the 2026-12-03 ablation priced it: it dropped 5 of the
38 attacks the deterministic layer surfaced, and it removed no false alarms, because the corpus
holds no invented quotes.

Eight cases were then built to make a model invent a quote, and all eight failed to produce one.
Four findings came back across two models, every one quoted from real text and every one
defensible. That is the measurement that settles the design: the failure to catch is not a missing
quote, it is a present quote attached to a conclusion the quote does not reach. A substring test
cannot see that, however the window is tuned.

## What the check is

A second pass that reads each finding's claim beside its own quote and the code around the cited
line, and returns one of three verdicts per finding.

- `supported`. The quote says what the claim says it says.
- `unsupported`. The quote is present and does not reach the claim.
- `unable`. The verdict could not be formed, for example because the file is unreadable or the
  quote spans code the pass cannot see.

Three outcomes rather than two, following the citation verifiers in the landscape entry, which
withhold a verdict when the quote cannot be checked instead of calling it a failure.

## What the check is not

It is not automated, it does not run a model, and it drops nothing.

Two non-goals in `docs/DESIGN.md` bind here. Algol reviews no code itself, and no engine is
auto-launched: the router recommends and the human runs it. So the support check has the same two
steps as `verify.py`, which is the existing precedent for a second pass over a finding.

  1. `prompt` assembles the request, pre-keyed to the findings so an answer correlates back.
  2. `ingest` folds the answer into the record.

Between those two steps a human runs whichever engine they chose. Algol assembles and folds.

## How a verdict is recorded

An `unsupported` verdict does not suppress the finding, lower its tier, or remove it.

The tier cannot be lowered, and the reason is structural rather than a policy choice.
`Finding.status` is the maximum tier over the finding's observations, so a tier is raised by
adding a stronger observation and there is no operation that lowers one. A refutation added as an
observation would therefore change nothing about the status while doing real damage elsewhere:
`Finding.evidence_digest()` is a digest over the distinct evidence strings of every observation,
and a human's decision is bound to that digest through `Disposition.evidence_sha256`. Adding any
observation changes the digest, which makes `decision_is_current()` false, which means running the
support check would silently un-decide every finding a human had already ruled on. That is the
opposite of what a governance layer is for.

So the verdict goes in its own field on the finding, outside the observation list and outside the
evidence digest:

```
support = {
  "verdict": "supported" | "unsupported" | "unable",
  "reason": "<one line, required>",
  "engine": "<what produced the verdict>",
  "by": "<who ran it>",
  "evidence_sha256": "<the finding's decision digest when the verdict was formed>",
  "reopens_if": ["<condition>", "..."],
}
```

The digest is carried for the same reason a decision carries one. When the finding's evidence later
differs, the verdict was formed on evidence the finding no longer has, so it is stale and is shown
as stale rather than trusted. A stale verdict is not deleted, because the fact that the check once
ran is itself part of the record.

Suppressing an unsupported finding stays the human's act, through `decide.py set --state suppress`.
The verdict's `reopens_if` conditions seed that decision, which is the pattern Algol already uses
for the gauntlet's P1 and P2 conditions. `decide.py list` shows the verdict beside the finding so
the human sees it when they rule.

## Failure is open

A check that cannot run leaves the finding exactly as it was. Anchoring's measured harm is dropping
real findings, so a support check that failed closed would compound the one error already priced.
This follows the official `claude-security` adversarial refute pass, which defaults to survive
unless refuted and keeps every candidate when its own call fails.

Concretely: an absent verdict for a finding leaves its `support` field unset, an `unable` verdict is
recorded as `unable` and changes nothing, and a malformed answer is refused whole rather than
partly applied.

## Why the presence test stays

The two tests answer different questions and the cheap one runs first. Presence is deterministic,
free, and catches a quote that is not in the file at all. Support is a judgment, costs an engine
run, and catches a quote that is in the file and does not carry the claim. A finding that fails
presence never reaches the support stage, which is the intended order: the support check reads only
findings whose quotes are real, and those are exactly the population where a present quote attached
to a wrong conclusion lives.

## What this deliberately does not touch

`policy_review.INSTRUCTION` and `policy_review.FINDING_SET_SCHEMA` are inputs to
`qualify.prompt_hash()`, so editing either one makes every qualification file in the repository
stale. The support check carries its own prompt in its own module and changes neither, so existing
qualifications stay valid.

The gate's set-aside path is also untouched. `gate._policy_rows` currently counts findings that
fail the presence test and discards them, so they survive only in the saved raw answer under
`.algol/runs/`. Whether that should become a recorded mark rather than a silent drop is a separate
decision, and it is not made here.

## Measurement, which is the open gap

The landscape entry found one number in the field measured against labelled ground truth:
QASecClaw cut false positives from 560 to 64 at a cost of 3.1 percent of recall, on 2,740 labelled
OWASP Benchmark cases. Algol's qualification corpus has no ground truth of that kind, which is why
the 2026-12-03 ablation could price anchoring's cost and not its benefit.

The support check inherits that gap. Until the corpus carries cases where the right verdict is
known, the check's own precision and recall cannot be stated, and this spec claims neither. The
eight fabricated-evidence cases are the start of such a corpus. Two of them are mislabelled clean,
because they draw fair findings, and the path-traversal clean case has the same fault. Correcting
those labels is the next piece of work, and it gates any claim about what the support check buys.
