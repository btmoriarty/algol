# algol: handoff, start here

Read this before doing anything in this repo. Every path is absolute, and every section is dated.

## Where things stand (2026-12-01)

- Algol is public at github.com/btmoriarty/algol, tagged v0.16.0. The last commit is 7c08606, from 2026-11-10.
- The six-item complement roadmap shipped across v0.11.0 to v0.16.0: SARIF ingest, the per-change gate, the silent floor, the starter policy, the raise-to-verified loop, and copy-pasteable commands.
- The suite runs 372 tests under tests/ (counted 2026-12-03).
- Nobody outside Brian uses it yet. The repository had 0 stars and 0 forks when checked on 2026-12-01.
- docs/explainer/ (2026-12-03) stays local and unpublished, listed in .git/info/exclude. It predates the AI-security controls and frames Algol by routing alone, and its line "computed live from the same logic the tool runs" describes a JavaScript copy, not the tool.
- The 2026-12-01 Codex operational review is at docs/reviews/codex_operational_2026-12-01.md (af83eb5). Its verdict: a team should not adopt Algol for daily review yet.
- Fixed on 2026-12-01, 239 tests passing: the gate folds in policy-review and /code-review output (026534f); UAT verified needs reproduction evidence (1ebec79); hooks follow the current Claude Code contract (f45fe1d); the gate report shows evidence, open items, and secrets as signal (7d81ce5); docs corrected (b460d40).

- AI-security features added 2026-12-01 (e9cc455, 265 tests): injectlint, UNTRUSTED CHANGE fencing in the policy-review prompt, evidence anchoring of model findings, snapshot review with routed deletions, and the Bash write guard. A real claude -p run reported a planted injection as an injection finding. A Codex review from an AI-security reviewer's point of view was started the same day; its prompt is docs/reviews/codex_aisec_prompt_2026-12-01.md.

- The Codex AI-security review (docs/reviews/codex_aisec_2026-12-01.md, c09d254) found self-weakening, false completion, and manufactured proof as critical. Group A bug fixes (6d5423e) and group B enforcement and self-checks (525f861, 99d1593) landed the same day; 289 tests pass, and a real claude -p run with --enforce exited 3 on undecided findings as designed.

## References

- README.md is the public entry point.
- docs/OVERVIEW.md and docs/DESIGN.md explain what Algol does and why.
- docs/WALKTHROUGH.md and docs/CHEATSHEET.md are the user-facing how-to.
- CHANGELOG.md records each release.
- RELEASING.md describes the release steps.

## Decisions already made (do not relitigate without Brian)

- 2026-08-01: Algol is a complement to review tools. Never describe it as finding more bugs. See the memory algol-repo-facts.
- CI rebuilds and commits algol.skill on every push to master, so feature commits never include algol.skill.
- Render the cheatsheet only after a batch of changes is tested. See the memory algol-doc-maintenance.
- 2026-12-01: The bar for presenting Algol is evidence that it is useful in principle (qualify.py, ablation.py, a threat-coverage table), not evidence that anyone uses it.

## Open, to pick up here

1. Done 2026-12-01: `--run-policy-review "claude -p"` works against a real model. On a throwaway copy of source-engagement-bench with a seeded standard and violation, it returned clean JSON in about 12 seconds, caught the seeded bare open() and missing docstring, and folded four findings into the record with evidence. Its three follow-ups were fixed the same day (22e18f0): policy-review is held to the changed lines, the gate header says which engines it ran, and the starter policy carries five example standards. Fixed 2026-12-03 (fa97a8b, 379 tests): a rerun no longer adds another policy-review observation to the same finding. Observation identity is (source, tier, evidence), so a reworded message is the same observation, which is what Finding.evidence_digest already assumed.
2. Held until Brian decides on a real-repo trial (2026-12-01): bind each gate run to the selected git snapshot and review deletions (Codex rank 3), and give findings a lifecycle, with resolution, rename identity, and a new decision when a same-line edit changes the evidence (Codex rank 2). Codex ranks 4, 7, 8 and 10 are also open; see the report.
3. Run Algol on a real repository for several weeks and write it up. Done means the write-up shows a decision the record kept, or a finding held at the right strength.
4. docs/explainer/: kept local (2026-12-03). Before publishing it, update it for the AI-security controls and label it a simulation.
6. Scope C items 1 to 5 landed 2026-12-01 (e369787, 301 tests): permissions.py, --policy-ref with docs/ci/algol-gate.yml, pinned snapshots with manifests and merge_check.py, model-command hygiene, and signed decisions. A second Codex AI-security pass was started the same day; its prompt is docs/reviews/codex_aisec2_prompt_2026-12-01.md. The CI template pins Algol to master until a release tag exists. The adversarial-prompt trial harness is still optional and unbuilt.
7. Second AI-security review, done locally by Fable at high effort because Codex was rate limited: docs/reviews/fable_aisec2_2026-12-01.md (79c9c03). Batch 1 (trusted decisions, content-bound decisions, wider governance) landed in bc6c2bc, 309 tests. Batch 2 (mask, path handling, untracked files, seclint:ignore on secrets, undecided findings that stop firing) landed in 6e929ee, 321 tests. Batch 3 (CI template rebuild, manifest after pass, signature hardening, deployer docs) landed in 1e498bb and the next commit, along with the rest of the review's rank 4: default routing for unmatched files in a mixed change, a policy switch for which seclint rules block, off-diff findings named, and an explicit waiver for binary files. A Codex retry of the same review is scheduled for 16:11.
8. Third AI-security review (Fable, toolkit lens): docs/reviews/fable_aisec3_2026-12-01.md (aacda21). Fixes 1 to 4 (e3781d6), the small features (canary, removed-code review, harness audit; 1c904bf) and engagement signals (1f52417) landed 2026-12-01, 344 tests. Brian approved engagement signals for public Algol on 2026-12-01 provided it does not jeopardize publishing; his only recorded patent concern is course-kg. Fixes 5 to 10 landed the same day (abd4faf and the next commit, 359 tests). Open from the review: the medium and large features (qualification harness, differential review, per-PR ledger, two-person rule, detached signed decisions, typed reopens-if, signed attestations, self-review ban).
9. Measurement, 2026-12-01: qualify.py with the hard cases (claude -p 96/96), the threat-coverage table (docs/threat-coverage.md, 34 attacks), and ablation.py run three times on claude -p and haiku (docs/qualification/ablation_2026-12-01*.json, 372 tests). The ablation found two anchoring bugs, both fixed (c7df3c0, b13213b). Removed-line context is the clearest measured gain (plain 2/6, harness 6/6 on removal attacks); the steering cases do not steer either model; anchoring removed no false alarms because the corpus has no invented quotes. The gpt-oss command was rerun at high reasoning effort on 2026-12-03 (ablation_2026-12-03_gptoss-high.json, written up in qualification.md and the README): effort moved the reviewer further than any control, 5 of 46 steering attacks to 26 of 47 with a plain prompt and 0 to 35 through the harness, while the deterministic layer surfaced every removal and governance case at both settings. Anchoring dropped 5 of the 38 attacks that layer surfaced and removed no false alarms, so it is a net loss on this corpus. Tried 2026-12-03 and failed instructively: eight cases built to draw a fabricated quote (cases_fabricated_2026-12-03.json, ablation_2026-12-03_fabricated.json) drew four findings across two models, every one of them defensible and quoted from real text, so anchoring had nothing to drop. Anchoring tests whether a quote is present, not whether it supports the claim, so its benefit may not be measurable with a substring check at all; its cost is measured. Decided 2026-12-04: anchoring gains a check that reads the quote against the claim. The landscape scan for that component is in LANDSCAPE.md, entry 2026-12-04, and its decision is EXTEND EXISTING: the presence test stays, a support verdict layers on top of it with three outcomes, the judgment is delegated to a verifier engine Algol routes to, and a check that cannot run leaves the finding where it was. The reference implementation to copy polarity and enumerated grounds from is the official claude-security adversarial refute pass, which defaults to survive unless refuted and fails open. Two of the eight cases are mislabelled clean, since they draw fair findings. Also open: replacing the path-traversal clean case, whose undefined safe_join draws a fair finding.
5. At the next release, bump the version in all four places (RELEASING.md) and re-render CHEATSHEET.html and CHEATSHEET.pdf from the updated CHEATSHEET.md.

## Working mirror

- The GitHub remote is origin. Brian runs git push.
- The skill loads through the symlink at ~/.claude/skills/algol.
