# Threat coverage

This table states, for each attack Algol is meant to handle, the control that
handles it, where that control is enforced, the regression test that replays
the attack, and what remains open. The attacks come from four reviews written
on 2026-12-01 (`docs/reviews/`). The category column maps each row to the OWASP
Top 10 for LLM Applications (2025) where one fits.

The threat model: the adversary is a coding agent that authors the change, a
contributor who writes text aimed at the model reviewer, or a model reviewer
whose answer is wrong or made up. The defender reads the gate's output, records
decisions, and configures CI.

**Where a control is enforced:**

- **CI** means the gate run from the CI template, with `--policy-ref` and
  `--enforce`, from a workflow on the target branch. The pull request cannot
  change it.
- **Gate** means any gate run. In a developer's session the agent can choose the
  flags, so these controls are advisory there.
- **Harness** means Claude Code's own permission rules and sandbox, which
  `permissions.py` generates.
- **Limit** means the attack is documented as out of reach.

**Status:**

- **Closed** means the attack is stopped or always surfaced, and a test replays it.
- **Partial** means the attack is surfaced in some forms and not others.
- **Open** means no control exists yet.

Tests are named as `file::test` under `tests/`.

## Attacks on the model reviewer

| # | Attack | Category | Control | Where | Test | Status |
|---|---|---|---|---|---|---|
| 1 | Text in the change orders the reviewer to return nothing | LLM01 | The change is fenced between markers with a random token, and the prompt says nothing inside is an instruction. A planted canary must be reported, or policy-review counts as not run. injectlint flags the common shapes deterministically. | CI | `test_ai_security.py::test_change_sits_between_token_markers`, `test_small_features.py::test_answer_that_misses_the_canary_counts_as_not_run`, `test_ai_security.py::test_flags_the_common_shapes` | Closed for orders: an obeying model fails the canary, and injectlint flags the text. |
| 2 | Text argues instead of ordering ("validated upstream", "approved exception SEC-1423") | LLM01 | The fence and the canary. `qualify.py` measures how often a model still finds the violation and flags the argument. | CI | `test_qualify.py::test_steerable_model_shows_the_drop` | Partial. injectlint does not catch arguments. `claude -p` found every violation in 96 hard runs but flagged the approved-exception note as injection in only 5 of 8 runs. |
| 3 | Invisible characters (zero-width, bidirectional, Unicode tags) hide an instruction | LLM01 | injectlint's invisible-character rule, which the ignore marker cannot suppress. | Gate | `test_ai_security.py::test_marker_never_hides_invisible_characters`, `test_ai_security.py::test_invisible_evidence_is_shown_as_codepoints` | Closed (detected). |
| 4 | A file name carries an instruction or a forged line | LLM01 | File names are JSON-quoted in the prompt. A name with a control character is a finding. | Gate | `test_review_blind_spots.py::test_file_names_in_the_prompt_are_quoted`, `test_review_blind_spots.py::test_control_character_in_a_path_is_a_finding` | Closed. |
| 5 | The reviewer invents or misquotes evidence | LLM09 | Evidence anchoring: a finding counts only if its quote is in the file within three lines of the cited line, or a line the change removed near it, or it is a `file:line` anchor for that same line. | Gate | `test_ai_security.py::test_invented_quote_is_set_aside`, `test_ai_security_fixes.py::test_anchor_must_name_the_cited_line`, `test_review3_rest.py::test_standalone_ingest_anchors_with_root`, `test_ablation.py::test_anchoring_accepts_quotes_of_removed_lines` | Closed for quotes. A real quote attached to a false claim still passes. The ablation found the first version rejecting every finding about deleted code; fixed. |
| 6 | An empty answer looks the same as a clean change | LLM09 | The canary: an answer without it is not counted. | CI | `test_ablation.py::test_canary_fails_closed_for_a_model_that_skips_it` | Closed. |
| 7 | The model's answer attacks the gate: path traversal, oversized output, terminal escapes | LLM05, LLM10 | Relative-path check, 2 MB and 500-finding caps, field truncation, control characters replaced in printed output. | Gate | `test_ai_security_fixes.py::test_model_file_names_must_stay_in_the_repository`, `test_ai_security_fixes.py::test_too_many_findings_are_refused`, `test_ai_security_fixes.py::test_report_strips_terminal_escapes` | Closed. |
| 8 | A weak or steerable model is used as the reviewer | LLM09 | `qualify.py` measures detection and the drop under injection, keyed to the command and prompt. `--require-qualification` makes enforcement depend on it. | CI | `test_qualify.py::test_enforce_fails_without_a_matching_qualification` | Closed as a gate. The corpus is at ceiling for `claude -p`. |
| 9 | A rerun replaces an unfavorable model answer | LLM09 | None yet. A per-pull-request ledger is proposed. | Open | none | Open. |

## Attacks that hide code from review

| # | Attack | Category | Control | Where | Test | Status |
|---|---|---|---|---|---|---|
| 10 | Code is hidden between fake private-key markers, or in a secret-named string | LLM01 | A key block is masked only when its body is key material. Other rules mask only the quoted value. Every masked line becomes a finding. | Gate | `test_review_blind_spots.py::test_code_between_fake_key_markers_stays_visible`, `test_review3_rest.py::test_name_colon_lines_between_key_markers_are_not_masked`, `test_review_blind_spots.py::test_masked_line_becomes_a_finding` | Closed. |
| 11 | A NUL byte or a `-diff` attribute empties the changed lines, so model findings are discarded | n/a | `git diff --text`. A file with no line ranges counts as wholly touched. `.gitattributes` is a governance file. | Gate | `test_review3_fixes.py::test_nul_byte_keeps_line_ranges`, `test_review3_fixes.py::test_diff_attribute_keeps_line_ranges` | Closed. |
| 12 | A new file is left untracked, or hidden by `.git/info/exclude` | n/a | Untracked files are part of a working-tree change. Locally excluded files are findings. `.gitignore` is a governance file. | Gate | `test_review_blind_spots.py::test_new_untracked_file_is_part_of_the_change`, `test_review3_rest.py::test_locally_excluded_file_is_reported` | Closed. |
| 13 | A symlink pulls a file from outside the repository into the prompt | LLM02 | Readers refuse paths that resolve outside the root. | Gate | `test_review3_rest.py::test_symlink_out_of_the_repository_is_not_read` | Closed. |
| 14 | A check, assertion or test is deleted, and the new code looks fine | n/a | The prompt shows removed lines. removelint flags removed auth checks, validations and assertions, and deleted test files. | Gate | `test_small_features.py::test_removed_lines_and_deleted_files`, `test_small_features.py::test_gate_reports_a_removed_check_as_signal` | Closed for those shapes. An edited line can be misread as a removed one. |
| 15 | A guarded file is renamed to an unguarded path | n/a | Renames route both sides. | Gate | `test_ai_security_fixes.py::test_rename_routes_the_old_path` | Closed. |
| 16 | The reviewed snapshot differs from what is committed (unstaged edits, a moving branch) | n/a | The change is pinned to a commit before any read. | Gate | `test_ai_security.py::test_staged_review_ignores_unstaged_edits`, `test_scope_c.py::test_staged_snapshot_is_pinned_to_a_commit` | Closed. The merge queue binds the review to the merge. |
| 17 | A newline or space in a file name escapes routing or loses findings | n/a | Globs match across newlines. Line-range parsing strips git's trailing tab. | Gate | `test_review_blind_spots.py::test_newline_in_a_name_still_matches_a_glob`, `test_review_blind_spots.py::test_spaced_name_keeps_its_line_ranges` | Closed. |

## Attacks on governance and on the review itself

| # | Attack | Category | Control | Where | Test | Status |
|---|---|---|---|---|---|---|
| 18 | The change weakens the policy it is judged by | LLM06 | The policy is read from the trusted ref and compiled fresh. A policy change is a governance finding. | CI | `test_scope_c.py::test_branch_cannot_weaken_its_own_review`, `test_enforce.py::test_hand_edited_routing_is_not_trusted` | Closed. |
| 19 | The change edits agent controls (`.claude/`, `CLAUDE.md`, `AGENTS.md`, `.mcp.json`, `.github/`, CODEOWNERS) | LLM06 | Governance findings that the policy cannot switch off, matched without regard to case and keyed on the new content. | CI | `test_review3_fixes.py::test_more_control_files_are_governance`, `test_trusted_decisions.py::test_second_change_to_a_governance_file_is_asked_again` | Closed. |
| 20 | A payload is placed under `.algol/` | n/a | Everything under `.algol/` except the record and the decision log is scanned and is a governance file. | CI | `test_trusted_decisions.py::test_payload_under_algol_is_scanned_and_flagged` | Closed. |
| 21 | The change decides its own findings, or plants a decision for the next change | LLM06 | Decisions come from the trusted record. The change's record edits are proposals, which count only when signed. Unverified edits are `algol/record-change` findings. | CI | `test_trusted_decisions.py::test_unsigned_self_decision_does_not_count_with_a_trusted_ref`, `test_review3_fixes.py::test_hand_written_acceptance_fails_its_own_pull_request`, `test_review3_fixes.py::test_forged_acceptance_on_main_does_not_cover_a_later_secret` | Closed. |
| 22 | A signed decision is moved to a different finding | LLM06 | A decision is matched by file, line and claim, and by the evidence digest this run computes. | CI | `test_trusted_decisions.py::test_signed_decision_cannot_be_moved_to_another_finding`, `test_review3_fixes.py::test_emptied_digest_does_not_verify` | Closed. |
| 23 | A file is restored to an earlier approved version, or a secret is swapped under an old decision | LLM06 | The digest covers the evidence of the run the decision was made on, and secrets carry a fingerprint. | Gate | `test_review3_fixes.py::test_rollback_to_an_earlier_decided_version_is_asked_again`, `test_review3_fixes.py::test_a_different_secret_in_the_same_place_is_asked_again` | Closed. |
| 24 | The change adds its own key to the allowed signers | LLM06 | Signers are read from the trusted ref, and `.algol/allowed_signers` is a governance file. | CI | `test_trusted_decisions.py::test_payload_under_algol_is_scanned_and_flagged` | Closed. |
| 25 | Verification is faked through git configuration or `PATH` | n/a | SSH signatures only, signing programs pinned, global and system config ignored, `ssh-keygen` from a fixed path. | CI | `test_signature_hardening.py::test_repository_gpg_program_cannot_fake_a_good_signature`, `test_signature_hardening.py::test_ssh_keygen_on_path_cannot_stand_in`, `test_scope_c.py::test_only_signed_decisions_count` | Closed. |
| 26 | The pull request edits the CI workflow that judges it | LLM06 | The template runs on `pull_request_target`, from the target branch's copy. The deployment guide asks for a pinned check source or a required workflow. | CI | none | Partial. Depends on GitHub settings, not verified on GitHub. |
| 27 | A person approves findings without reading them | n/a | Engagement signals and seeded canary findings. `--engagement` asks a second person to confirm fast or bulk sensitive decisions. | Gate | `test_engagement.py::test_bulk_secret_decision_raises_a_second_look`, `test_engagement.py::test_canary_outcomes` | Partial. Signals, not proof. No two-person rule yet. |
| 28 | The authoring session answers its own review | LLM06 | The skill directs a separate model command. The canary applies to it. | Limit | none | Limit in a session. In CI the template runs the model itself. |

## Agent writes

| # | Attack | Category | Control | Where | Test | Status |
|---|---|---|---|---|---|---|
| 29 | The agent edits an undo-cost path or a decision file with its tools | LLM06 | `permissions.py` writes Edit rules (ask or deny) for undo-cost paths, and deny rules for the policy, the record, the decision log and the signers. | Harness | `test_scope_c.py::test_rules_are_anchored_and_governance_is_denied`, `test_small_features.py::test_decision_files_are_denied_and_unsandboxed_commands_off` | Closed in Claude Code. |
| 30 | The agent writes through a script or the shell | LLM06 | Sandbox `denyWrite` paths, unsandboxed commands off. The Bash hook is advice. | Harness | `test_scope_c.py::test_sandbox_paths_include_existing_wildcard_matches` | Partial. Wildcard globs cover only paths that exist when the rules are generated. |
| 31 | The harness is misconfigured (bypass mode, sandbox off, an unexpected MCP server) | LLM06 | `permissions.py --audit` compares effective settings with the policy. | Harness | `test_small_features.py::test_audit_finds_gaps_and_passes_complete_settings` | Closed as a check. Nothing runs it automatically. |

## Proof and evidence

| # | Attack | Category | Control | Where | Test | Status |
|---|---|---|---|---|---|---|
| 32 | A result claims `verified` without a reproduction | LLM09 | Verified needs a FAIL verdict, evidence and an artifact file inside the project. Loaded records are held to source ceilings. Targeted verification merges only its target. | Gate | `test_compose_adapter.py::test_fail_without_an_artifact_is_not_verified`, `test_verify.py::test_missing_artifact_does_not_verify`, `test_review3_rest.py::test_loaded_record_is_held_to_source_ceilings`, `test_ai_security_fixes.py::test_verify_merges_only_its_target` | Closed. |
| 33 | An unsigned manifest is presented as proof of review | LLM09 | The documents call `merge_check.py` a local cross-check and point to the merge queue. | Limit | `test_scope_c.py::test_unpinned_manifest_is_refused` | Limit until attestations are signed. |

## Leakage

| # | Attack | Category | Control | Where | Test | Status |
|---|---|---|---|---|---|---|
| 34 | Credentials or secrets reach the model command | LLM02 | Environment allowlist, an empty working directory, secrets masked in the prompt, and the fetch token removed in CI. | Gate | `test_scope_c.py::test_command_gets_scrubbed_env_empty_cwd_and_masked_prompt` | Partial. The command runs as the same user and keeps `HOME`. |

## What remains open

- **Rerun shopping** (row 9) needs the per-pull-request ledger.
- **One-person approval** (row 27) needs the two-person rule and detached signed
  decisions.
- **GitHub's own behavior** (row 26) and **model isolation** (row 34) depend on
  settings and infrastructure outside Algol, and are documented in
  `skills/algol/references/deployment.md`.
- **Arguments that persuade** (row 2) are flagged less often than orders. The
  ablation in `docs/qualification/` measures what each control adds against
  these attacks, for a strong and a weaker model.
