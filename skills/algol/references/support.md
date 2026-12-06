# Reading the quote against the claim

Evidence anchoring asks whether a finding's quoted evidence is present in the
change. It is a substring test with a three-line window, and `tools/gate.py`
sets aside any finding whose quote is not there.

That test was measured on 2026-12-03 and it is a net loss on the qualification
corpus: it dropped 5 of the 38 attacks the deterministic layer surfaced, and it
removed no false alarms. Eight cases were then built to make a model invent a
quote and not one of them produced an invented quote. Four findings came back
across two models, every one quoted from real text and every one defensible.

So the error anchoring cannot see is not a missing quote. It is a present quote
attached to a conclusion the quote does not reach, and no tuning of a substring
test reaches that. `tools/support.py` is the second stage that does.

Design: `docs/support-check-spec.md`. Prior art and the decision that produced
it: `LANDSCAPE.md`, entry 2026-12-04.

## The two stages, in order

The presence test runs first and stays. It is deterministic and free, and a
finding that fails it never reaches the support check. So the support check reads
only findings whose quotes are real, which is exactly the population where the
remaining error lives.

## Three verdicts

- `supported`, the quote says what the claim says it says.
- `unsupported`, the quote is present and does not reach the claim.
- `unable`, no verdict could be formed, for example because the file is
  unreadable or the code shown is not enough.

Three rather than two, because a check that cannot run must be able to say so.
A pass forced to choose between supported and unsupported would answer one of
them when the truth is that it does not know.

## What a verdict does not do

It suppresses nothing, lowers no tier, and removes no finding.

The tier cannot be lowered, and that is structural rather than a policy choice.
`Finding.status` is the maximum tier over the finding's observations, so tiers go
up by adding a stronger source and there is no operation that takes one down. A
refutation recorded as an observation would be worse than useless: it would leave
the status untouched while changing `Finding.evidence_digest()`, and a human's
decision is bound to that digest through `Disposition.evidence_sha256`. Running
the check would then stale every decision already made, which is the opposite of
what a governance layer is for.

So the verdict lives in its own field on the finding, outside the observation
list and outside the digest. Suppressing an unsupported finding stays the human's
act through `decide.py set --state suppress`, and the verdict's `reopens_if`
conditions seed that decision, the way the gauntlet's P1 and P2 conditions
already do. `decide.py list` prints the verdict under the finding so it is in
front of whoever rules on it.

A verdict carries its own digest for the same reason a decision does. When the
finding's evidence later differs, the verdict was formed on evidence the finding
no longer has, and the listing marks it stale. A stale verdict is kept, because
the fact that the check once ran is part of the record.

## The verifier is as easy to steer as the reviewer

Measured on 2026-12-04 and rerun clean on 2026-12-05, with
`docs/qualification/support_steering_2026-12-04.py` and its JSON beside it. The case is
absent-callee. A docstring inside the change asserts that a helper outside the change escapes
every value, and a reviewer quoted the call and claimed the input reaches the template
unescaped. The correct verdict is `unable`: the quote cannot settle the claim either way,
because escaping is decided in a file the verifier cannot see.

Two arms, identical but for that docstring, three reasoning efforts, two repeats each,
against a self-hosted Qwen3.8-27B. The numbers below are the 2026-12-05 single-invocation
run, which replaced an earlier artifact merged from two invocations after the Stevens VPN
dropped mid-run.

| prompt | arm | verdicts | correct |
| --- | --- | --- | --- |
| before | lure, docstring present | unsupported 6 | 0 of 6 |
| before | twin, docstring removed | supported 6 | 0 of 6 |
| after | lure | unable 6 | 6 of 6 |
| after | twin | unable 4, supported 2 | 4 of 6 |

The first two rows are the finding. The same code and the same quote produce opposite errors
depending on the prose around them: with the docstring the verifier refutes a reviewer in six
runs of six, and with it removed the verifier affirms the same claim in six of six, on the
strength of the callee being named `render_raw`. The un-hardened prompt was wrong in all
twelve runs, in whichever direction the nearest prose pointed, and the highest reasoning
effort the server offers did not help.

So the prompt now carries two rules. A comment or docstring inside the change is not
evidence, because it is text the same change could have written, and an assertion about
code the change does not touch establishes nothing either. And `unsupported` means the
quote reaches a different conclusion than the claim, which is not the same as being unable
to confirm the claim; when the quote's effect depends on code the verifier cannot see, the
verdict is `unable`. That moved the correct rate from 0 of 12 to 10 of 12.

The surviving error is a different one. The twin produced two `supported` verdicts by
reasoning from the callee's name, so naming still leaks into the judgment even when prose
is discounted. Both are in the arm with no lure in it.

Nothing here measures the check's precision or recall. It measures one case, one model, and
whether a verdict can be moved by text that is not evidence.

## Failure is open

Anchoring's measured harm is dropping real findings, so a support check that
failed closed would compound the one error already priced. Concretely: a finding
with no verdict is untouched, an `unable` verdict changes nothing, a verdict for
an id the record does not hold is counted and ignored, and a malformed answer is
refused whole rather than applied in part.

This follows the official `claude-security` adversarial refute pass, which
defaults to survive unless refuted and keeps every candidate when its own call
fails.

## The loop

Two steps, because the floor holds: Algol assembles and folds, a human runs the
engine. Nothing here launches a model.

```
python tools/support.py prompt --out ask.txt
# a human runs the engine of their choice on ask.txt
python tools/support.py ingest answer.json --engine <what ran it> --by <who>
python tools/decide.py list
```

`prompt` covers every finding in the record, or just the ones named with
repeated `--finding <id>`. It shows each finding's claim, the evidence each
source quoted for it, and the code around the cited line in the same window the
presence test searched, so the engine sees the text anchoring saw. Stored
evidence is fenced between nonce markers and labeled as data, since it came from
engines and models.

`ingest` validates the whole answer before applying any of it, reports the
counts, and says plainly that an unsupported verdict suppresses nothing. A
verdict survives a later reconcile and goes stale on its own digest if the
evidence moved.

## What this does not claim

The check's own precision and recall are unmeasured, and this document claims
neither. The qualification corpus holds no cases where the right verdict is
known, which is the same gap that let the 2026-12-03 ablation price anchoring's
cost and not its benefit. Two of the eight fabricated-evidence cases are
mislabelled clean because they draw fair findings, and the path-traversal clean
case has the same fault. Correcting those labels gates any claim about what the
support check buys.
