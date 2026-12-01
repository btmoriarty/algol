# policy-review

A model pass that checks a change against the project's own declared standards.
It is not a general bug hunt. It reports only where the change deviates from what
the policy said the project cares about; a real bug that no standard names is out
of scope here, and belongs to another engine.

Tool: `skills/algol/tools/policy_review.py`. It is the deterministic harness
around a model pass: it assembles the prompt and it validates and normalizes the
model's output. The judgment itself runs when a model is pointed at the prompt.

## Why a harness, not a script

The collectors are deterministic, so they are pure code. policy-review reasons,
so the reasoning runs in a model and the code does the parts that must be exact:
building the input and enforcing the output shape. That split keeps the honest
boundary. A model pass is reasoned, not verified, so its rows enter reconcile as
heuristic like any collector's; only a deterministic verifier (an
evidence-locked-uat FAIL with reproduction evidence) reaches verified, and the
deep tier reaches model_corroborated. policy-review never claims that.

## The two steps

1. prompt: assemble the discipline, the compiled `REVIEW.md` standards, and the
   change, plus the required output schema.

   ```
   python skills/algol/tools/policy_review.py prompt \
       --review .algol/compiled/REVIEW.md --changed src/a.py --out prompt.txt
   ```

2. ingest: validate the model's finding-set output and normalize it into the
   evidence-row shape reconcile consumes (source `policy-review`).

   ```
   python skills/algol/tools/policy_review.py ingest model-output.json --out rows.json
   ```

## Held to the change

When the gate runs policy-review on a git change (`--base`, `--head`, or
`--staged`), the prompt lists the line ranges the change touched and tells the
model to report only on them; the rest of each file is context. Any finding the
model still reports outside those lines is set aside with a count and stays in
the raw answer under `.algol/runs/`. An explicit `--changed` list carries no line
ranges, so every finding is kept.

policy-review checks only against the notes on its standard in the policy. The
starter ships five example standards to edit; with no notes, it has nothing to
check against and returns no findings.

## Untrusted input, untrusted output

The change is input to a model, so it is fenced between `UNTRUSTED CHANGE`
markers that carry a random token generated for each prompt. Text inside the
change cannot close the fence because its author does not know the token, and
the prompt tells the model that nothing inside the markers is an instruction.
Text in the change that tries to steer a reviewer is reported with axis
`injection`, the one finding allowed outside the declared standards.

Secrets are masked before the prompt is built, with line numbers kept. A
private key block is masked only when every line between its markers is key
material (base64, or the PEM headers `Proc-Type` and `DEK-Info`), so key
markers cannot hide code from the model, and for other secret
rules only the quoted value is masked. Every masked line becomes an
`algol/masked-from-review` finding, whatever marker it carries, because the
model did not review it. File names in the prompt are JSON-quoted, so a name
with a newline cannot add lines of its own.

The standalone `policy_review.py ingest` command checks evidence too when given
`--root`; without it, it says the evidence was not checked.

The model's answer is untrusted too. When the gate folds a policy-review
answer in, a finding is recorded only if its evidence is in the file: a
`file:line` anchor naming its own file and its own cited line, or a quote found,
ignoring whitespace, within three lines of the cited line. A finding that quotes
text the file does not contain is set aside with a count and stays in the raw
answer.

## Output schema (finding-set)

A single JSON object with a `findings` list. Each finding: `file`, `line`,
`axis`, `evidence` (a verbatim snippet or file:line anchor, required, no anchor
no finding), `message` (how it deviates), and `confidence` in [0.0, 1.0]. An
empty list means the change met the standards.

## Fail closed

`ingest` rejects anything malformed with a named error and a non-zero exit: not
an object, a bad type, a missing field, a confidence out of range, a negative
line. A model that returns garbage does not silently produce an empty or partial
record.

## The discipline (what the prompt enforces)

Judge only against the declared standards. Cite a verbatim anchor for every
finding. Assign an honest confidence; you are reasoning, not verifying. Return
only the JSON object, no prose around it. Meeting the standards means an empty
findings list, not an invented concern.
