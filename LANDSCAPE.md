# Algol landscape

This scan is late and it is partial. Algol is at v0.16.0 with a design of record, an acceptance
audit and 210 tests, so the gate that says scan before you design was missed. This file starts
the record anyway, with one entry. The full scan across product, research and adjacent-field
framings is still owed, and `docs/diy-comparison-spec.md` answers a narrower question, whether
the governance layer beats a competent do-it-yourself setup, rather than cataloguing what else
exists.

Neutral restatement of the function: read a project's versioned standards, decide which review
engine sees a given change, ingest and reconcile findings from several engines without raising
their evidence tier, and keep each human decision with the conditions that would reopen it.

## Entry, 2026-12-03: PwnGraph

**PwnGraph**, `xspartian/pwngraph`, MIT, v1.0.0 (https://github.com/xspartian/pwngraph,
https://pwngraph.com/).

  What it does: loads a running agent, enumerates its real tool surface, and has its own LLM
  write fresh payloads for six attack classes (indirect injection, tool poisoning, prompt
  exfiltration, shell injection, file read injection, memory poisoning), mapped to the OWASP
  LLM Top 10 and the OWASP Top 10 for Agentic Applications. An adaptive loop called NEXUS
  sends one payload at a time and chooses the next from the verdict. Impact is decided by a
  canary token: a marker planted in a poisoned document and later observed inside a
  `web_search` argument is the proof, rather than a reading of what the model said. Findings
  go to Neo4j as an attack graph, with JSON and SARIF written to an output directory, and
  `pwngraph diff` compares a scan against a saved baseline as a CI regression gate. It
  requires an OpenAI key, a reachable Neo4j, and an explicit `--authorized` flag.

  Reported results: none. No benchmark, no corpus, no measured detection rate. Fourteen stars,
  twenty commits, no published release at the time of this entry, and Claude is listed as the
  second contributor.

  Draw from: two things. The first is the oracle. PwnGraph decides whether an attack worked by
  observing a planted token arrive somewhere it should not, which is the same discipline as
  Algol's rule that a tier comes from a source and never from agreement. A canary observed in
  a tool argument is deterministic evidence, so it reads at `verified` by Algol's own ceiling
  rules, where a model asserting that an attack succeeded would not. The second is the SARIF
  output, which `sarif_adapter.py` already ingests from CodeQL, Semgrep, bandit, gitleaks and
  ruff. PwnGraph would enter the record as another source with its own tool name, and it would
  be the first one that attacks the running harness rather than reading the code.

  Falls short: it is a reviewer of a running system, not a governance layer, so it competes
  with nothing Algol does. Its canary oracle catches impact shaped like exfiltration and
  undercounts the rest. Framework coverage is thin, with plain Python, LangChain and LangGraph
  supported, while MCP and the Claude Agent SDK are both listed as under development, so it
  cannot point at the agents in this house today. It generates every payload through OpenAI,
  which puts the target's tool descriptions on a third party's servers. With no reported
  results, its central claim about finding the paths that actually work has nothing behind it.

Decision: **ADOPT AS A SOURCE, LATER.** No change to Algol's design, and nothing to build now.
When PwnGraph covers MCP, test whether its SARIF passes through `sarif_adapter.py` unchanged
and what tier its canary-proved findings should carry. The tier question is the interesting
one, because a deterministic runtime proof arriving from a third-party tool is the first case
where a source outside `evidence-locked-uat` has a claim on `verified`.

What would change it. If PwnGraph publishes measured results against a corpus, it becomes
evidence for the threat-coverage document rather than a possible source. If it stays unmeasured
and unmaintained, drop it.

## Entry, 2026-12-04: reading the quote against the claim

Scanned before the design. The subject is one component, not a whole tool. Brian decided on 2026-12-04 that
evidence anchoring should gain a check that reads the quoted evidence against the finding's claim,
after the 2026-12-03 ablation measured anchoring's cost at 5 of 38 surfaced attacks with no
measured benefit, and after eight cases built to draw a fabricated quote drew four defensible
findings instead. Reported numbers below are each source's own unless a line says otherwise.

Neutral restatement of the function: take a natural-language claim about a source text together
with a quoted excerpt of that text, and decide whether the excerpt supports the claim, rejecting
the claim when it does not. The alternate phrasings searched were groundedness or faithfulness
checking against a grounding document, citation verification where a passage is checked against
the sentence citing it, natural-language inference with the quote as premise and the claim as
hypothesis, and false-positive triage of static analysis findings.

### Comparables

**MiniCheck**, Tang, Laban and Durrett, EMNLP 2024, paper and released models
(https://arxiv.org/abs/2404.10774).

  What it does: predicts, for one claim and one grounding document, whether the document supports
  the claim, as a binary judgment per sentence. The contribution is a small fine-tuned model
  trained on synthetic data built to need multi-sentence reasoning, which ordinary inference
  datasets do not supply.

  Reported results: the abstract claims GPT-4 level accuracy at 400 times lower cost, with
  MiniCheck-FT5 at 770M parameters reaching GPT-4 accuracy and beating all systems of comparable
  size, measured on a new benchmark called LLM-AggreFact. The abstract gives no per-dataset score,
  which was confirmed by reading the page itself.

  Draw from: the task framing is the one Algol needs, a claim and a document in, a supported or
  unsupported decision out, with no requirement that the claim quote the document. Also the idea
  that this check does not need a frontier model, which matters because Algol routes by undo cost
  and a cheap check can run on every finding.

  Falls short: it judges a claim against a document, not a claim against a specific quote the
  claimant chose, so it would not catch the case where the quote is real, present, and about
  something else. It also ships as a model to run, which adds a dependency Algol does not have,
  and it was trained on summarization and fact-checking text rather than code.

**AlignScore**, Zha, Yang, Li and Hu, UC San Diego, ACL 2023, paper and released model
(https://arxiv.org/abs/2305.16739, https://github.com/yuh-zha/AlignScore).

  What it does: scores alignment between two texts on a continuous scale from zero to one, built
  from a single function trained on roughly 4.7M examples unified from seven tasks including
  inference, question answering, paraphrase and fact verification. The claim is split into
  sentences and the context into chunks, scored pairwise and aggregated.

  Reported results: the authors fine-tuned RoBERTa at 125M and 355M parameters and report the
  355M version matching or beating metrics built on much larger models, evaluated on 22 datasets
  of which 19 were unseen in training. MiniCheck's authors report MiniCheck-FT5 improving on
  AlignScore by 4.3 percent overall and winning on 6 of 10 datasets, which is a competitor's
  claim. A 2026 paper reports both near 0.79 and 0.83 on RAGTruth depending on the setting. None
  of these numbers was verified here.

  Draw from: a continuous score rather than a binary verdict, which fits Algol's tier model better
  than a yes or no, since a weak score could lower a finding's tier instead of dropping it.

  Falls short: the same mismatch as MiniCheck, plus a sensitivity to chunking that a code diff
  would aggravate.

**The claude-security adversarial refute pass**, Anthropic, installed locally at
`~/.claude/plugins/marketplaces/claude-plugins-official/plugins/security-guidance/hooks/llm.py`.

  What it does: after a first pass produces candidate vulnerabilities, a second model is told to
  disprove each one, with the system prompt setting the default to survive unless concrete refuting
  evidence is found. The refute prompt names specific grounds for rejection, including that the
  cited vulnerable code does not appear on any added line of the diff and is unchanged context in
  a touched file. Off-diff candidates face a stricter bar, requiring the model to name the diff
  line that enables the sink. When schema retries are exhausted the pass fails open and keeps every
  candidate.

  Reported results: none published with the plugin. A secondhand figure of under one percent of
  findings marked incorrect was seen in search results for Anthropic's code review and is not
  treated as evidence here.

  Draw from: three things, and this is the entry worth copying from. The explicit default, survive
  unless refuted, is the right polarity for a check whose measured cost is dropping real findings.
  The named refutation grounds turn a vague judgment into an enumerated one, which is what Algol
  does with standards already. The fail-open behavior on a failed call is the decision Algol has to
  make and is made here in the direction that does not silently suppress findings.

  Falls short: it is specific to security findings on a diff, it is one engine's internal stage
  rather than a check a policy layer can require of any engine, and its verdict does not survive
  into a record that another engine's findings also enter.

**The Claude Code `/code-review` verify pass**, Anthropic, a feature of the installed command, with no
published paper, observed in this session's own `ReportFindings` tool contract.

  What it does: runs a verification stage after the review and stamps each surviving finding with
  a verdict of CONFIRMED or PLAUSIBLE, with the field absent when no verify pass ran. The ultra
  variant fans the verification out across subagents, one per finding.

  Reported results: none published.

  Draw from: the verdict as a first-class field on a finding, distinguishing a checked finding from
  an unchecked one without discarding either. That is closer to what Algol should record than a
  drop.

  Falls short: it is one engine. A finding arriving from Semgrep, from a SARIF file, or from the
  gauntlet carries no such verdict, and Algol exists precisely because findings arrive from several
  places.

**QASecClaw**, Ameen, Alam and Islam, May 2026 preprint
(https://arxiv.org/abs/2605.01885).

  What it does: reduces false positives in static application security testing with a multi-agent
  LLM pipeline over Semgrep output.

  Reported results: F1 of 90.93 percent against 78.39 percent for Semgrep alone, false positives
  cut from 560 to 64, an 88.6 percent reduction, at a 3.1 percent cost in recall, on OWASP
  Benchmark v1.2, which is 2,740 labelled Java test cases across 11 weakness categories. These are
  the authors' numbers, read from the abstract page itself.

  Draw from: the measurement design is the one Algol's qualification work needs. A labelled corpus
  with ground truth lets the cost in recall be stated beside the gain in precision, which is
  exactly the trade the 2026-12-03 ablation could not price.

  Falls short: it triages whole findings against the code, not a claim against its own quote, and it
  is a pipeline for one scanner, so no other engine can call it.

**Refute-or-Promote**, Agarwal, April 2026 preprint
(https://arxiv.org/abs/2604.19049).

  What it does: an adversarial stage-gated multi-agent review that tries to kill candidate defects
  before disclosure.

  Reported results: roughly 79 percent of 171 candidates killed across a 31-day campaign on 7
  targets, labelled a retrospective aggregate, and an 83 percent prospective kill rate on a subset
  of 30. Outcomes include 4 CVEs. The kill rate is the share of candidates the pipeline rejected,
  not a precision measured against labelled ground truth, which the abstract states.

  Draw from: the staging. Cheap gates run before expensive ones, which is the shape Algol's router
  already has.

  Falls short: no ground truth, so the kill rate cannot distinguish dropping noise from dropping
  real findings, which is the question that made this scan necessary.

**The citation-verifier family**, several small public repositories and hosted tools, including
citefix (https://github.com/aaaa255/citefix), CiteCheck
(https://github.com/Jean-Regis-M/citecheck) and SciSpace's Citation Verifier
(https://scispace.com/guides/introducing-scispace-citation-verifier-do-your-sources-support-your-claims).

  What it does: checks whether a cited source supports the sentence citing it. CiteCheck requires a
  verbatim quote and withholds any verdict whose quote cannot be found word for word in the
  retrieved source. citefix requires a quoted abstract sentence for a supporting verdict and
  verifies that quote against the abstract. Pith's `verify_citation` returns supports, partly
  supports, contradicts, or not addressed, with the best supporting sentence quoted.

  Reported results: none. Two of the three repositories are hackathon projects.

  Draw from: the two-stage gate, which is the design this entry concludes with. The presence test
  is kept and the support test is layered on top, with a third outcome for a quote that cannot be
  checked, rather than one test replacing the other. Pith's four-way verdict beats a binary one,
  since a quote that partly supports a claim is the common real case.

  Falls short: all of it works on prose and citations, none of it on code, and none of it is
  maintained at a level that would justify a dependency.

Also seen: CIVER (https://arxiv.org/abs/2610.36010), causal intervention verification for code
review, and Sifting the Noise (https://arxiv.org/abs/2601.22952), a comparative study of LLM agents
for vulnerability false-positive filtering. Both sit inside the triage framing QASecClaw already
represents. CodeRabbit's Runtime Analysis, in closed beta, verifies a finding by reproducing it at
runtime, which is a stronger oracle than reading a quote and a different mechanism. Semgrep
Assistant triages findings and assesses exploitability, with a vendor-reported 95 percent agreement
rate that was not verified here.

### Evidence on the function

The support check is itself a review judgment, so its own reliability is part of the scan.

Are LLMs Reliable Code Reviewers, Jin and Chen, February 2026 (https://arxiv.org/abs/2603.00539),
tests requirement conformance judgement and finds systematic overcorrection, with more detailed
prompts leading to higher misjudgment rates. The abstract reports no metric values and names no
dataset, which was confirmed by reading the page. It proposes a fix-guided verification filter with
no reported result. The finding that matters here is the direction: a reviewer asked to judge
conformance tends to find fault, which is the failure mode a support check would add rather than
remove if it were asked to find fault with the quote.

A July 2026 report on CodeRabbit comments, seen in search results and not read in full, found
developers rejecting 56.3 percent of agentic reviews with false positives the largest stated
reason. A July 2026 blog post asserts that no vendor-independent measurement of a general-purpose
AI code reviewer's false-positive rate in production is publicly available. Both are leads rather
than citations.

Against that, QASecClaw's 88.6 percent false-positive reduction at a 3.1 percent recall cost is the
one number in this scan measured on a labelled corpus, and it says the function can work when the
corpus has ground truth. Algol's own corpus does not yet, which is the gap this scan exposes.

### Venue or official-tool check

Algol has no single venue, so the check runs against the engines it routes to and the record it
writes. The answer is that every first-party engine Algol routes to already runs a verification
stage of its own. Claude Code's `/code-review` stamps CONFIRMED or PLAUSIBLE. The official
claude-security plugin, installed on this machine, runs an adversarial refute pass with a
fail-open default. Semgrep Assistant triages. CodeRabbit is building runtime reproduction. None of
them exposes that verdict as a field a policy layer can require, read, or reconcile across engines,
and a SARIF file from CodeQL or bandit carries nothing of the kind. So the judgment exists in the
engines and the policy over it does not exist anywhere.

### Crowded-space verdict

The space is crowded twice over and in two different fields. Groundedness checking is a mature
research area with released models, MiniCheck and AlignScore being the ones a new entrant is
compared against. False-positive triage of code findings is crowded with 2026 preprints and with
vendor features, QASecClaw being the one with real numbers. Writing a new checker into Algol would
enter both fields at once and lose to both. What is not crowded is the policy layer: nobody ships a
rule that says a finding needs a support verdict, which engine supplies it, and what happens when
none does.

### Differentiation decision

Decision: EXTEND EXISTING.

Extend Algol's existing engine routing and tier model with a support verdict, and delegate the
judgment to a verifier Algol routes to rather than implementing a checker inside Algol. Algol keeps
what Algol is for, which is the policy that a finding needs a support verdict, the choice of which
engine supplies it, the treatment of a missing verdict, and the recording of the verdict in the
reconciliation record where another engine's findings also live. The claude-security refute pass is
the reference implementation to copy the polarity and the enumerated grounds from, and it is already
on the machine.

The substring presence test stays. The support check layers on top of it as a second stage with
three outcomes rather than two, because the measured failure was not a missing quote but a present
quote attached to a conclusion the quote does not reach. A check that cannot run has to leave the
finding where it was, following claude-security's fail-open default, since anchoring's measured
harm is dropping real findings and a fail-closed support check would compound it.

Rationale: building a checker inside Algol would contradict the design of record, which says Algol
reviews nothing itself, and it would put a new model call on a path whose own measured error is
over-rejection. Routing the judgment out keeps the architecture intact and keeps the verdict
auditable, because a verdict with a named source has a tier under Algol's existing ceiling rules
while a verdict Algol produced itself would not. What would change the decision: a released
groundedness model small enough to run locally and accurate enough on code as well as prose would
make ADOPT viable for the judgment stage, and MiniCheck is the candidate to test. If a labelled
corpus shows the support check dropping real findings at the rate anchoring does, the decision
becomes STOP and anchoring comes out.

### Datasets and sources to reuse

LLM-AggreFact, the benchmark released with MiniCheck, unifies several grounding and fact-checking
datasets and is the nearest thing to a ready-made evaluation for the judgment stage, on prose rather
than code. OWASP Benchmark v1.2, 2,740 labelled Java cases across 11 weakness categories, is the
corpus QASecClaw measured on and is the model for what Algol's own qualification corpus lacks,
which is ground truth that lets a recall cost be stated beside a precision gain. The eight
fabricated-evidence cases written on 2026-12-03 stay in the repository as the start of that corpus,
with the two mislabelled ones corrected.

### Search record

Run on 2026-12-04. Product and open-source framing: open source groundedness checker, citation
verification tool, does the cited passage support the statement, attribution evaluation. Research
framing: claim verification against cited quote with MiniCheck and AlignScore named, LLM code review
false positive filtering 2026. Platform and vendor framing: CodeRabbit, Semgrep Assistant and
SonarQube verify finding evidence, plus a direct read of the installed claude-security and
`/code-review` tooling on this machine. Adjacent-field framing: citation verification in academic
writing, which is where the two-stage gate came from. Four arXiv pages were fetched and their
abstracts read directly. The framings stopped returning new systems
after the fourth query.
