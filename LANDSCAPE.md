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
