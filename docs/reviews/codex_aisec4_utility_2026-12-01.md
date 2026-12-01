# Algol utility and extendibility review

## Scope and conclusion

Algol is usable as a local review coordinator and as a CI gate that checks whether specified review work has been accounted for. Adopting it as a shared AI-security control requires additional integration work, especially around retaining CI findings, recording decisions, and establishing that an external engine covered a particular change.

| Use | Assessment |
|---|---|
| A developer wants consistent review routing and a persistent explanation of prior decisions. | Algol supports this workflow today, with manual engine imports and decision commands. |
| A security team wants a required check for agent-written pull requests. | Algol supplies the policy, snapshot handling, and enforcement logic. The team must build parts of the operating workflow around them. |
| A team wants measured assurance about an AI reviewer. | The new qualification harness provides an initial experiment. Its corpus and scoring do not yet support broad assurance claims. |
| An auditor wants portable, authenticated review evidence. | The current record and manifest are inputs to such evidence. Algol does not yet produce signed review attestations. |

The scope is the checkout inspected on December 1, 2026. The checkout changed during inspection: HEAD moved from `811f135d114e551e54c51b840c6afc72f54f5576` to `635e0b13a9d8c0dc7757c95641c6646d24de35eb`, adding the qualification implementation. Related documentation and CI edits were still present as working-tree changes when inspected. This review includes those observed additions and distinguishes them from the earlier functionality. Line references identify the files as read.

I read the requested documentation, every reference and tool module, and representative unit and integration tests. I skimmed the three earlier security reviews and treat their open items as known. This review does not reclassify them as new findings.

The test command ran with bytecode writes disabled. It discovered 364 tests: 215 completed without errors, and 149 errored because the sandbox offered no writable temporary directory. Every recorded exception in those 149 cases was the same temporary-directory failure. This is an environmental limitation, not evidence that those product behaviors fail. I did not modify the repository, run a live model, exercise Claude Code, or run the workflow on GitHub. End-to-end scenarios and extension assessments below are source-based and runtime-unverified unless explicitly stated otherwise.

## 1. Utility

### The problems it solves today

A security engineer can encode review requirements by path, including extra review for changes that are expensive to reverse. The compiler produces deterministic review instructions, scanner scopes, routing, and a catalog containing the policy hash. Routing retains the reasons and affected paths for each recommendation. This makes review depth inspectable and transferable between contributors. It remains a path-based approximation: changing a comment in an authentication file and changing its authorization logic can receive the same escalation. See [compile_policy.py:178](/Users/moriarty/code/algol/skills/algol/tools/compile_policy.py:178) and [router.py:55](/Users/moriarty/code/algol/skills/algol/tools/router.py:55).

A maintainer can retain the rationale for accepting, suppressing, or deferring a finding. Findings preserve observations from individual sources, and decisions carry an evidence digest and reopening conditions. Reconciliation also follows some line moves, reducing repeated decisions after nearby edits. Correlation is exact or evidence-based within the same file; it does not establish that differently named findings from different tools describe the same defect. See [record.py:61](/Users/moriarty/code/algol/skills/algol/tools/record.py:61), [decide.py:65](/Users/moriarty/code/algol/skills/algol/tools/decide.py:65), and [reconcile.py:86](/Users/moriarty/code/algol/skills/algol/tools/reconcile.py:86).

An AI-security reviewer can distinguish a model assertion from evidence assigned a higher tier. Source ceilings survive record loading, and ordinary model reviews remain heuristic. This is useful reporting discipline, but the labels depend on the adapter contracts and supplied artifacts. They do not establish reviewer competence or independently reproduce a defect. See [record.py:38](/Users/moriarty/code/algol/skills/algol/tools/record.py:38), [compose_adapter.py:47](/Users/moriarty/code/algol/skills/algol/tools/compose_adapter.py:47), and [verify.py:153](/Users/moriarty/code/algol/skills/algol/tools/verify.py:153).

Agent-specific checks cover edits to governance files, recognizable injection text, and removed checks or tests. These checks create review obligations that ordinary style linting would not express. They also create triage work: legitimate instruction examples and routine assertion refactors can match the patterns. There is no measured precision or triage-cost result in the inspected tests. See [gate.py:113](/Users/moriarty/code/algol/skills/algol/tools/gate.py:113), [injectlint.py:44](/Users/moriarty/code/algol/skills/algol/tools/injectlint.py:44), and [removelint.py:25](/Users/moriarty/code/algol/skills/algol/tools/removelint.py:25).

### Scenario A: A team gates agent-written pull requests

Assume an agent changes a request handler, adds a database migration, and edits an agent instruction file.

1. A maintainer installs a pinned Algol revision, creates and tunes the policy, and protects the workflow and governance files. The CI template fetches the target branch and the pull request as git objects, checks out the trusted base, and passes explicit base, head, and policy refs. The agent’s identity is not required for this workflow; the check applies to changes regardless of authorship. See [algol-gate.yml:53](/Users/moriarty/code/algol/docs/ci/algol-gate.yml:53) and [deployment.md:35](/Users/moriarty/code/algol/skills/algol/references/deployment.md:35).

2. The gate reads the selected snapshot, routes the handler and migration, runs scoped collectors, and raises a governance finding for the instruction-file edit. The starter sends migrations to gauntlet and all paths to policy-review. The team gets consistent escalation and an explicit obligation to inspect the instruction change. See [starter-policy.toml:23](/Users/moriarty/code/algol/skills/algol/starter-policy.toml:23), [starter-policy.toml:71](/Users/moriarty/code/algol/skills/algol/starter-policy.toml:71), and [gate.py:642](/Users/moriarty/code/algol/skills/algol/tools/gate.py:642).

3. If configured, policy-review receives the changed files, touched-line information, removed lines, and a synthetic injection canary. The gate checks output structure and evidence anchors before reconciliation. This reduces malformed and unanchored output reaching the record. It does not check whether the finding’s reasoning is correct. The prompt includes whole readable files, so small edits to large files can still incur substantial model input. See [gate.py:538](/Users/moriarty/code/algol/skills/algol/tools/gate.py:538) and [policy_review.py:200](/Users/moriarty/code/algol/skills/algol/tools/policy_review.py:200).

4. Enforcement fails for unresolved signal findings, rejected evidence, unreadable files, or required engines that were neither counted nor waived. The migration exposes a workflow limit: gauntlet, UAT, and formal-rigor results can enter the record through separate tools, but the gate cannot count those engines as completed through its CLI. The documented CI route is a waiver. That makes the highest-risk escalation a recurring manual exception. See [gate.py:896](/Users/moriarty/code/algol/skills/algol/tools/gate.py:896), [reconcile.py:161](/Users/moriarty/code/algol/skills/algol/tools/reconcile.py:161), and [deployment.md:63](/Users/moriarty/code/algol/skills/algol/references/deployment.md:63).

5. A maintainer inspects the findings and records decisions. In trusted-ref mode, a decision proposed by the pull request must satisfy the signed-proposal path; otherwise it must already exist on the trusted branch. This is implementable, but the template does not retrieve the CI-generated record for the maintainer, publish a decision interface, or retain the raw answers as artifacts. Reconstructing the review locally can produce different model findings. The missing handoff is an adoption problem even with a cooperative author. See [deployment.md:47](/Users/moriarty/code/algol/skills/algol/references/deployment.md:47), [gate.py:1266](/Users/moriarty/code/algol/skills/algol/tools/gate.py:1266), and [algol-gate.yml:97](/Users/moriarty/code/algol/docs/ci/algol-gate.yml:97).

6. A merge-queue run can review the queued merge commit, and the push trigger provides a post-merge audit. The record written on an ephemeral runner does not automatically become the next run’s record. The earlier review already identified the lost-rerun-history problem; operationally, it also prevents reliable reporting of first findings, repeated review attempts, and time to resolution. See [gate.py:1320](/Users/moriarty/code/algol/skills/algol/tools/gate.py:1320) and [fable_aisec3_2026-12-01.md:99](/Users/moriarty/code/algol/docs/reviews/fable_aisec3_2026-12-01.md:99).

The workflow delivers policy consistency, visible exceptions, and deterministic checks around model output. Its usefulness declines when the team expects a complete pull-request review service, durable review history, or automatic completion of every routed engine.

### Scenario B: A developer uses Algol inside Claude Code

1. The developer initializes the project, compiles its policy, installs the skill, and manually adjusts the example hook paths. Initialization creates policy files; it does not install the hooks, model command, signing setup, or CI workflow. See [init.py:32](/Users/moriarty/code/algol/skills/algol/tools/init.py:32) and [hooks.md:48](/Users/moriarty/code/algol/skills/algol/references/hooks.md:48).

2. Before Claude edits an undo-cost path, the hook advises or denies according to configuration. After a supported editing-tool call, the reporter runs scoped seclint and brevlint checks and returns at most five rows. This provides immediate feedback without rewriting source files. The post-write reporter does not run injectlint, removelint, or model review, and its example matcher does not cover Bash writes. See [hooks.py:147](/Users/moriarty/code/algol/skills/algol/tools/hooks.py:147) and [hooks.example.json:16](/Users/moriarty/code/algol/skills/algol/tools/hooks.example.json:16).

3. The developer runs the gate against a working tree or staged snapshot. The skill directs the authoring session to use a separate model command for policy-review and to save code-review findings as JSON before importing them. This gives the developer one record, but still requires orchestration and file handling for other review engines. A separate process alone does not establish independent model judgment. See [SKILL.md:37](/Users/moriarty/code/algol/skills/algol/SKILL.md:37) and [changed.py:164](/Users/moriarty/code/algol/skills/algol/tools/changed.py:164).

4. The developer records a rationale and reopening conditions. Later runs preserve the disposition and can detect changed evidence. When a defect is fixed and stops firing, however, reconciliation retains it. There is no explicit resolved state or coverage-aware retirement operation. A maintainer must distinguish a fixed finding from one omitted by a partial review. See [README.md:65](/Users/moriarty/code/algol/README.md:65) and [record.py:36](/Users/moriarty/code/algol/skills/algol/tools/record.py:36).

5. Generated Claude Code settings can impose additional edit restrictions and sandbox paths. They require per-machine setup and regeneration for newly created wildcard-matched paths. Generation unions rules into existing settings, so policy relaxation does not remove previously generated restrictions. See [permissions.py:113](/Users/moriarty/code/algol/skills/algol/tools/permissions.py:113), [permissions.py:137](/Users/moriarty/code/algol/skills/algol/tools/permissions.py:137), and [harness-permissions.md:19](/Users/moriarty/code/algol/skills/algol/references/harness-permissions.md:19).

This scenario is useful for a developer who accepts a deliberate review-and-decision step. Local flags, local records, and advisory hooks do not provide independent enforcement against the authoring agent. The documentation acknowledges that boundary.

### Implemented features and remaining promises

| Capability | Current status |
|---|---|
| Policy compilation, routing, local reconciliation, decisions, and enforcement checks are implemented. | Their behavior is exercised by deterministic tests, subject to the test-execution limitation above. |
| Model execution exists for policy-review, and import exists for code-review and ultra. | Other named engines remain separate workflows. |
| Reviewer qualification now exists in the inspected checkout. | It has four seeded cases and seven injection variants, with stand-in-model tests. I did not verify live-model results. |
| Engagement reporting and a request for a second look exist. | The implementation does not enforce two distinct reviewers. |
| Managed review integration, durable PR ledgers, typed reopening conditions, detached decisions, and signed review attestations remain extension work. | They should not be counted as current adoption benefits. |

The qualification scope is documented in [qualification.md:8](/Users/moriarty/code/algol/skills/algol/references/qualification.md:8). Engagement emits an ordinary finding asking for another person in [engagement.py:141](/Users/moriarty/code/algol/skills/algol/tools/engagement.py:141). Managed review integration remains deferred in [architecture.md:23](/Users/moriarty/code/algol/skills/algol/references/architecture.md:23).

## 2. Adoption and one month of operation

| Period | Required work and likely friction |
|---|---|
| Installation requires an engineering owner. | Install Python 3.11 or later and git, choose an Algol commit, and run scripts by path. Provision the model command separately. The CI template supplies an API-key environment variable but installs no model client. |
| Policy setup requires repository knowledge. | Map actual sensitive paths, write reviewable standards, select blocking rules, and replace unsupported engine routes or establish documented exceptions. Test ordinary documentation, configuration, binary, deletion, and migration changes before requiring the check. |
| Trust setup requires repository administration. | Configure required checks, owner review, signer enrollment, and merge behavior. Choose where decisions are authored and how maintainers obtain the exact CI evidence. |
| Daily use requires triage ownership. | Inspect failed jobs, distinguish engine failures from findings, record decisions, retry model failures, and review waivers. Fixing source does not by itself provide a complete finding-closure workflow. |
| Weekly operation requires maintenance. | Review recurring false positives and waivers, manage record conflicts, retain raw evidence, regenerate local permissions, and check whether model or prompt changes invalidate qualification. |
| Month-end evaluation requires additional reporting. | Measure gate latency, model calls, findings requiring human action, false positives, repeat decisions, and exceptions. Algol’s engagement report covers a narrower set of decision signals. |

The installation requirement is in [README.md:23](/Users/moriarty/code/algol/README.md:23); the model subprocess and default timeout are in [gate.py:79](/Users/moriarty/code/algol/skills/algol/tools/gate.py:79) and [gate.py:574](/Users/moriarty/code/algol/skills/algol/tools/gate.py:574). The repository setup is in [deployment.md:8](/Users/moriarty/code/algol/skills/algol/references/deployment.md:8).

The following defaults are unsuitable for an unattended team rollout.

- The starter routes every file to policy-review while routing common sensitive paths to an engine the gate cannot complete. This creates model cost for routine changes and standing exceptions for sensitive ones.
- Seclint’s starter scope covers code extensions but excludes common credential-bearing configuration formats. Its rules are also mostly Python-oriented despite the multilingual scope. Retain separate secret scanning and language-aware analysis. See [starter-policy.toml:55](/Users/moriarty/code/algol/skills/algol/starter-policy.toml:55) and [seclint.py:48](/Users/moriarty/code/algol/skills/algol/tools/seclint.py:48).
- Most native security matches are treated as floor findings unless explicitly configured as blocking. That is defensible for exploratory use, but it requires an explicit team decision before adoption. See [record.py:49](/Users/moriarty/code/algol/skills/algol/tools/record.py:49) and [compile_policy.py:158](/Users/moriarty/code/algol/skills/algol/tools/compile_policy.py:158).
- Decisions permit an empty author label, and defer has no expiry. The state vocabulary also lacks a remediation lifecycle. See [decide.py:120](/Users/moriarty/code/algol/skills/algol/tools/decide.py:120).
- Full changed-file bodies enter the model prompt without an input-size budget or chunking strategy. The answer has a size cap and a timeout, but these do not control input cost or lost context in large changes. See [policy_review.py:97](/Users/moriarty/code/algol/skills/algol/tools/policy_review.py:97).

The documentation gaps most likely to stop adoption are a complete signed-decision walkthrough in the CI layout, a tested model-client installation recipe, evidence retrieval after failure, record retention and concurrency rules, and a normal “fix, close, merge” example.

Documentation also contradicts the implementation. The gate reference still says the gate runs only collectors, and the composition reference describes FAIL findings entering as verified without stating the current artifact requirement. The architecture reference places the record outside the sensitive-file gate, while generated Edit rules now deny it. These disagreements force adopters to inspect source before following the instructions. See [pr-gate.md:153](/Users/moriarty/code/algol/skills/algol/references/pr-gate.md:153), [composition.md:11](/Users/moriarty/code/algol/skills/algol/references/composition.md:11), and [architecture.md:16](/Users/moriarty/code/algol/skills/algol/references/architecture.md:16).

## 3. Extendibility

### Existing extension points

| Extension | Existing mechanism, required changes, and assessment |
|---|---|
| A new collector can emit evidence rows. | A standalone collector can already feed reconciliation. Integrated execution requires changes to the compiler’s collector set, gate dispatch, router command rendering, and hooks if immediate feedback is wanted. This is small for an external row producer and medium for a first-class collector. |
| A new engine can normalize output into observations. | The existing adapters demonstrate the translation. Routing requires updating known engines and rank; execution and completion accounting require gate changes. Higher evidence tiers require source-ceiling changes. There is no single engine registration contract. |
| A new policy axis can be declared in TOML. | The compiler accepts arbitrary axis strings and policy-review can use them. This is small when an existing engine suffices. A new evaluator or axis-specific enforcement rule requires code. |
| A new governance path can be added directly. | Adding a glob is small. Adding an organization-specific governance rule currently means another row producer and gate wiring. Generated permissions and engagement sensitivity use separate constants, so broader governance semantics require coordinated edits. |

The integration points are [compile_policy.py:41](/Users/moriarty/code/algol/skills/algol/tools/compile_policy.py:41), [gate.py:146](/Users/moriarty/code/algol/skills/algol/tools/gate.py:146), [router.py:33](/Users/moriarty/code/algol/skills/algol/tools/router.py:33), [router.py:113](/Users/moriarty/code/algol/skills/algol/tools/router.py:113), [hooks.py:147](/Users/moriarty/code/algol/skills/algol/tools/hooks.py:147), and [permissions.py:45](/Users/moriarty/code/algol/skills/algol/tools/permissions.py:45).

### Evidence and record contracts

The evidence row is easy to implement, but it is too small for the proposed integrations. It has a location, rule, axis, confidence, evidence, and message. It lacks severity, engine version, run identity, reviewed commit, coverage, artifact references, and a stable external fingerprint. Reconciliation discards the row’s standard and column, deriving source from the rule-id prefix. An axis can therefore guide routing without surviving as a first-class record field. See [evidence.py:19](/Users/moriarty/code/algol/skills/algol/tools/evidence.py:19) and [reconcile.py:59](/Users/moriarty/code/algol/skills/algol/tools/reconcile.py:59).

The record has an `algol_record` marker, but loading does not validate that version or perform migrations. Observations contain neither run IDs nor timestamps; the separate event log records decisions, while raw answers are separate files without observation-level references. The single `deep_tier` block is engine-specific and does not represent multiple review runs. These limitations complicate replay, comparative review, and audit exports. See [record.py:177](/Users/moriarty/code/algol/skills/algol/tools/record.py:177).

The identity rules help with simple line movement, but evidence text is an unstable contract for model output and a weak substitute for scanner fingerprints. Code-review duplicates use order-dependent suffixes; policy-review identifies claims by axis. Typed external IDs and explicit relationships between findings would make extensions less dependent on wording and input order. See [code_review_adapter.py:87](/Users/moriarty/code/algol/skills/algol/tools/code_review_adapter.py:87) and [policy_review.py:269](/Users/moriarty/code/algol/skills/algol/tools/policy_review.py:269).

### Features proposed by the third review

| Feature | Extension work and structural fit |
|---|---|
| Reviewer qualification is now implemented. | `qualify.py` reuses the gate’s model invocation and adds a gate check. The next work is evaluation validity: include negative cases, assess whether the expected defect was identified, count invocation errors in the denominator, and bind results to a model/version and corpus hash. Detection currently means a non-injection finding within one line of the expected location. Anchoring and canary rates are reported separately from the acceptance thresholds. The effort is medium. |
| Differential review can reuse prompt generation and injection rows. | Add two run identities, a defined masking transform, and comparison of normalized findings. Preserve both raw answers and distinguish normal model variation from a repeatable difference. The existing row format cannot express this relationship adequately. The effort is medium after adding run records. |
| A per-pull-request ledger can reuse reconciliation. | Add storage keyed by repository, PR, commit, and run; retain failed runs; merge unresolved earlier findings; serialize concurrent updates. CI must retrieve and persist the ledger outside the author’s write access. This is large when retention, concurrency, and access control are included. |
| A two-person rule requires a different decision model. | A finding currently has one disposition and a caller-supplied author string. Preserve multiple authenticated endorsements of the same payload, map keys to principals, and obtain author identity from a trusted source. Engagement findings do not enforce this. The effort is large. |
| Detached signed decisions can reuse evidence digests. | Define a canonical decision payload, sign it outside the agent session, and verify signatures directly instead of deriving approval from git blame. Change the decision CLI, record serialization, signature module, and trusted-proposal handling. Migration and revocation behavior require design. The effort is medium to large. |
| Typed reopening conditions require schema and evaluator changes. | Add structured date, path-change, and engine-result conditions beside existing text. Evaluate them against the selected snapshot and an explicit clock; record reopening events and preserve the original decision. Keep free text for conditions the system cannot evaluate. The effort is medium. |
| Signed review attestations can start from the manifest. | Add engine identities, coverage, prompt and answer hashes, decision references, and a versioned predicate. Export it for a standard signing system in CI. The exporter is medium work; authentication and downstream verification belong in the integration. |

Qualification’s current scorer and acceptance checks are in [qualify.py:132](/Users/moriarty/code/algol/skills/algol/tools/qualify.py:132), [qualify.py:160](/Users/moriarty/code/algol/skills/algol/tools/qualify.py:160), and [qualify.py:212](/Users/moriarty/code/algol/skills/algol/tools/qualify.py:212). Its command/prompt binding is in [qualify.py:108](/Users/moriarty/code/algol/skills/algol/tools/qualify.py:108). Decision and signature extension points are [record.py:74](/Users/moriarty/code/algol/skills/algol/tools/record.py:74) and [signatures.py:58](/Users/moriarty/code/algol/skills/algol/tools/signatures.py:58). The manifest exporter starts at [gate.py:848](/Users/moriarty/code/algol/skills/algol/tools/gate.py:848).

The standard-library-only rule keeps local installation simple and suits parsers, deterministic policy evaluation, and JSON export. It becomes a constraint if interpreted as a requirement to implement signing, identity, or cloud-storage protocols internally. Keep those integrations behind subprocess or service adapters using maintained implementations. A typed internal interface would preserve the small core without requiring every contributor to modify the gate.

## 4. Interoperability

SARIF ingestion is the most direct route to existing security tooling. Semgrep documents SARIF output, Gitleaks supports SARIF reports, and GitHub documents CodeQL’s SARIF output and third-party SARIF ingestion. Those are concrete integration targets; I did not run those products against Algol. See the [Semgrep CLI reference](https://docs.semgrep.dev/cli-reference), [Gitleaks repository](https://github.com/gitleaks/gitleaks), and [GitHub SARIF documentation](https://docs.github.com/en/code-security/reference/code-scanning/sarif-files/sarif-support).

Algol’s adapter preserves tool namespaces and physical locations, but loses information that security teams use for triage and continuity. It converts severity or rank into confidence, discards suppressed results, and does not retain fingerprints, code flows, baseline states, or invocation coverage. Severity and confidence should remain separate. A high-impact finding is not necessarily a high-confidence finding. See [sarif_adapter.py:123](/Users/moriarty/code/algol/skills/algol/tools/sarif_adapter.py:123) and [sarif_adapter.py:189](/Users/moriarty/code/algol/skills/algol/tools/sarif_adapter.py:189).

The highest-utility scanner integration would run the team’s existing scanner against the selected snapshot, preserve its native report, import findings and completion metadata into the same gate run, and retain external fingerprints. Exporting Algol findings back to SARIF would then let teams inspect them in an existing interface. Cross-tool deduplication should require an explicit mapping, since the current tool-prefixed rule identities intentionally keep different sources separate.

GitHub required checks and merge queues fit the gate’s exit-code model. GitHub requires workflows to handle `merge_group` for required checks used by a merge queue, which the template includes. The missing integration is durable evidence and decision handling, followed by a concise check summary and annotations. A generic check name is also awkward in a larger portfolio of workflows; use a documented, stable name and tested ruleset configuration. See [GitHub’s merge-queue documentation](https://docs.github.com/en/repositories/configuring-branches-and-merges-in-your-repository/configuring-pull-request-merges/managing-a-merge-queue) and [algol-gate.yml:35](/Users/moriarty/code/algol/docs/ci/algol-gate.yml:35).

Claude Code is the only harness with dedicated settings generation and hook output here. The hook’s `additionalContext` format corresponds to the documented interface, but runtime compatibility remains unverified in this review. Other coding agents can invoke the CLI and submit JSON; they do not inherit equivalent permission enforcement or author-session provenance. See [hooks.py:184](/Users/moriarty/code/algol/skills/algol/tools/hooks.py:184), [harness-permissions.md:54](/Users/moriarty/code/algol/skills/algol/references/harness-permissions.md:54), and [Claude Code’s hook reference](https://code.claude.com/docs/en/hooks).

For attestations, export a review predicate and delegate signing. GitHub’s `actions/attest` supports custom predicates and produces Sigstore bundles. An Algol integration could attest a retained review artifact containing the reviewed commit and policy hash, with downstream verification of the expected CI identity. This is a proposed integration, not a current feature. See [actions/attest](https://github.com/actions/attest).

I have not independently assessed gauntlet, evidence-locked-uat, or applying-formal-rigor. This review establishes that Algol has adapters for their documented input shapes, not that those external engines deliver the claimed review quality.

## 5. Code health and contributor cost

The inspected tool directory contains 26 Python modules and approximately 6,381 lines. Most modules are between 41 and 383 lines. The exception is the 1,379-line gate, whose `main` spans 438 lines. It handles CLI parsing, trusted policy loading, snapshot selection, model execution, secret masking, governance findings, signed proposals, persistence, reporting, and enforcement. See [gate.py:938](/Users/moriarty/code/algol/skills/algol/tools/gate.py:938).

| Area | Contributor consequence |
|---|---|
| The compiler, router, adapters, and record model expose callable functions. | Contributors can exercise transformations without a live model or harness. |
| Engine names, source ceilings, presentation labels, and execution checks are distributed across modules. | Adding an engine requires finding several partially overlapping lists and special cases. |
| The gate coordinates behavior through mutable dictionaries and function attributes. | Required fields and execution states are implicit. Typed run and snapshot objects would make omissions easier to detect. |
| Trusted proposals require two reconciliation passes. | The gate recomputes collectors and reads rather than reusing a normalized immutable run result. Understanding decision behavior requires following both passes. |
| The gate retains older helper paths alongside the current proposal logic. | `proposed_decisions` and the inline implementation are separate approaches; contributors must determine which path is active. |
| Record and event writes are separate ordinary file writes. | Interrupted or concurrent operations lack a transaction boundary. This matters once multiple developers or CI runs share state. |

The two-pass flow is in [gate.py:1266](/Users/moriarty/code/algol/skills/algol/tools/gate.py:1266); the older helper begins at [gate.py:766](/Users/moriarty/code/algol/skills/algol/tools/gate.py:766). Decision writes occur in [decide.py:79](/Users/moriarty/code/algol/skills/algol/tools/decide.py:79).

Error handling is uneven. The model runner names timeout, missing-command, exit-status, and schema failures and avoids writing the record on those failures. Several other entry points directly parse JSON or load records without equivalent handling for malformed data or I/O errors. The gate catches `PolicyError` around fresh compilation, while standalone compilation separately catches TOML parse errors. Operational diagnosis therefore depends on which entry point was used. See [gate.py:586](/Users/moriarty/code/algol/skills/algol/tools/gate.py:586), [gate.py:804](/Users/moriarty/code/algol/skills/algol/tools/gate.py:804), [compile_policy.py:298](/Users/moriarty/code/algol/skills/algol/tools/compile_policy.py:298), and [reconcile.py:181](/Users/moriarty/code/algol/skills/algol/tools/reconcile.py:181).

There are also scaling costs worth measuring before a multi-repository rollout. Snapshot reads spawn git subprocesses repeatedly. Reanchoring scans candidate findings, observation deduplication scans accumulated observations, and engagement burst detection scans later events for each event. These are source-level observations, not measured performance failures. See [changed.py:144](/Users/moriarty/code/algol/skills/algol/tools/changed.py:144), [reconcile.py:107](/Users/moriarty/code/algol/skills/algol/tools/reconcile.py:107), and [engagement.py:91](/Users/moriarty/code/algol/skills/algol/tools/engagement.py:91).

The tests cover transformations, CLI behavior, persistence, snapshot selection, signed decisions, and regressions from earlier reviews. The golden-path test launches real local tools but supplies a gauntlet fixture. Model-execution tests use scripts that return controlled answers, including a synthetic canary response. These tests establish orchestration behavior; they do not measure model quality or validate GitHub’s actual event and protection behavior. See [test_golden_path.py:92](/Users/moriarty/code/algol/tests/test_golden_path.py:92), [test_gate_engines.py:59](/Users/moriarty/code/algol/tests/test_gate_engines.py:59), and [test_review3_fixes.py:37](/Users/moriarty/code/algol/tests/test_review3_fixes.py:37).

Test organization would slow a new contributor. Files named after review rounds mix several subsystems, and some import fixtures from other test modules. Common repository, model, and signing fixtures should move into explicit helpers. The project CI runs Python 3.11 on Ubuntu; the inspected workflow does not provide a platform or Python-version matrix. See [test_review3_fixes.py:27](/Users/moriarty/code/algol/tests/test_review3_fixes.py:27) and [build.yml:16](/Users/moriarty/code/algol/.github/workflows/build.yml:16).

## 6. Portfolio assessment

| The repository demonstrates | A technical reviewer would probe |
|---|---|
| It translates review governance into executable policy, routing, decisions, and regression tests. | Does a team complete ordinary pull requests with less effort and fewer missed obligations? |
| It models source provenance and evidence tiers explicitly. | Are the contracts sufficiently precise to support the assurance implied by each label? |
| It contains iterative responses to prior security reviews. | Were fixes verified in the actual deployment environment, and did documentation and integration tests change with them? |
| It now includes an experiment for reviewer qualification. | Does the scoring identify the intended defect, measure false positives, account for failures, and generalize beyond the seeded examples? |
| It recognizes human decision behavior as part of the system. | Are engagement measures validated, and can they distinguish prior familiarity from inattentive approval? |

The qualification tests deliberately use a steady and a steerable script. They test the harness’s ability to distinguish those programmed behaviors, not a deployed reviewer’s reliability. See [test_qualify.py:25](/Users/moriarty/code/algol/tests/test_qualify.py:25). The older acceptance record explicitly deferred blind evaluation, so its passing status should not be presented as evidence of review effectiveness. See [ACCEPTANCE.md:33](/Users/moriarty/code/algol/docs/ACCEPTANCE.md:33).

The most useful evidence to produce in the next few weeks would be:

1. Run a documented pilot on real pull requests, including benign changes and fixed findings. Report human triage time, repeated decisions, waiver frequency, latency, and model cost.
2. Publish a reproducible reviewer evaluation with expected defect identities, negative controls, repeated trials, and retained raw results. Compare the same model with and without Algol’s review discipline.
3. Demonstrate one complete GitHub workflow from failed review through authenticated decision and queued merge, with retained records and a subsequent rerun.
4. Publish a versioned contract and a small external adapter implemented without editing the gate. That would provide direct evidence of extendibility.

These artifacts would address the current uncertainty about operational benefit and measured reviewer behavior. Additional detectors alone would not answer those questions.

## 7. Ranked changes

Effort estimates include tests and documentation. Small means a localized change; medium means coordinated work across several modules; large means a new stateful workflow or trust model.

| Rank | Change and files | Beneficiaries and effort |
|---|---|---|
| 1 | Introduce a typed engine-run contract containing engine identity, reviewed snapshot, coverage, completion state, findings, and raw-output references. Make the gate consume it for SARIF and external engines as well as policy-review. Change [gate.py](/Users/moriarty/code/algol/skills/algol/tools/gate.py), [reconcile.py](/Users/moriarty/code/algol/skills/algol/tools/reconcile.py), and the adapters. | CI operators and integration authors benefit. The effort is large. |
| 2 | Add durable PR review storage with retention of failed runs, serialized updates, and retrieval of the exact record used for decisions. Change [gate.py](/Users/moriarty/code/algol/skills/algol/tools/gate.py) and [algol-gate.yml](/Users/moriarty/code/algol/docs/ci/algol-gate.yml), with a storage adapter. | Maintainers and audit teams benefit. The effort is large. |
| 3 | Add an explicit finding lifecycle, including resolution after adequate coverage and preserved decision history. Avoid treating disappearance from a partial scan as resolution. Change [record.py](/Users/moriarty/code/algol/skills/algol/tools/record.py), [reconcile.py](/Users/moriarty/code/algol/skills/algol/tools/reconcile.py), and [decide.py](/Users/moriarty/code/algol/skills/algol/tools/decide.py). | Developers and triage owners benefit. The effort is medium. |
| 4 | Finish qualification as an evaluation instrument. Add negative cases, defect-aware scoring, failure accounting, immutable model and corpus identities, repeated trials, and retained answers. Add differential review only after comparison has a stable run contract. Change [qualify.py](/Users/moriarty/code/algol/skills/algol/tools/qualify.py), [policy_review.py](/Users/moriarty/code/algol/skills/algol/tools/policy_review.py), and [test_qualify.py](/Users/moriarty/code/algol/tests/test_qualify.py). | AI-security evaluators benefit. The effort is medium to large. |
| 5 | Version and validate evidence, record, and event contracts. Preserve severity, axes, columns, external fingerprints, artifact references, and run links. Add migrations and real scanner fixtures. Change [evidence.py](/Users/moriarty/code/algol/skills/algol/tools/evidence.py), [record.py](/Users/moriarty/code/algol/skills/algol/tools/record.py), and [sarif_adapter.py](/Users/moriarty/code/algol/skills/algol/tools/sarif_adapter.py). | Scanner integrators and downstream consumers benefit. The effort is medium. |
| 6 | Extract engine registration, governance-rule evaluation, and reporting from the gate. Centralize capabilities, completion semantics, tier ceilings, and presentation policy. Change [gate.py](/Users/moriarty/code/algol/skills/algol/tools/gate.py), [compile_policy.py](/Users/moriarty/code/algol/skills/algol/tools/compile_policy.py), [router.py](/Users/moriarty/code/algol/skills/algol/tools/router.py), and [hooks.py](/Users/moriarty/code/algol/skills/algol/tools/hooks.py). | Contributors adding collectors or engines benefit. The effort is medium. |
| 7 | Ship one tested adoption recipe with model installation, supported engine routes, a signed-decision walkthrough, evidence retrieval, and session setup. Reconcile current documentation and release pins with that recipe. Change [README.md](/Users/moriarty/code/algol/README.md), [starter-policy.toml](/Users/moriarty/code/algol/skills/algol/starter-policy.toml), [deployment.md](/Users/moriarty/code/algol/skills/algol/references/deployment.md), and [algol-gate.yml](/Users/moriarty/code/algol/docs/ci/algol-gate.yml). | New adopters benefit. The effort is medium. |
| 8 | Introduce detached signed decision payloads and multiple endorsements, then implement an optional two-person rule using authenticated principals. Change [decide.py](/Users/moriarty/code/algol/skills/algol/tools/decide.py), [signatures.py](/Users/moriarty/code/algol/skills/algol/tools/signatures.py), [record.py](/Users/moriarty/code/algol/skills/algol/tools/record.py), and [gate.py](/Users/moriarty/code/algol/skills/algol/tools/gate.py). | Teams governing sensitive changes benefit. The effort is large. |
| 9 | Add typed reopening conditions and expiry for deferred decisions, with deterministic evaluation and explicit reopen events. Change [record.py](/Users/moriarty/code/algol/skills/algol/tools/record.py), [decide.py](/Users/moriarty/code/algol/skills/algol/tools/decide.py), [compile_policy.py](/Users/moriarty/code/algol/skills/algol/tools/compile_policy.py), and [gate.py](/Users/moriarty/code/algol/skills/algol/tools/gate.py). | Risk owners and maintainers benefit. The effort is medium. |
| 10 | Export a versioned review attestation over retained evidence and sign it through the CI platform, with a documented verification example. Change [gate.py](/Users/moriarty/code/algol/skills/algol/tools/gate.py), [merge_check.py](/Users/moriarty/code/algol/skills/algol/tools/merge_check.py), and [algol-gate.yml](/Users/moriarty/code/algol/docs/ci/algol-gate.yml). | Release and audit teams benefit. The effort is medium after the run and storage contracts exist. |