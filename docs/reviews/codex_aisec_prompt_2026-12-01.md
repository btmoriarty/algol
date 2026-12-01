You are an AI security engineer. Your team is deciding whether to deploy Algol, the repository in the current directory, as a control around AI coding agents and AI code reviewers in a high-stakes environment. You want it to work, and you will be the one blamed if it fails against an adversary. Review it as that person.

Algol is a review control plane for Claude Code. It routes each change to review engines by policy and undo-cost, folds engine findings into one record without upgrading their evidence tier, and keeps human decisions with reopens-if conditions. Read README.md, CHANGELOG.md (the "Unreleased" sections describe today's changes), skills/algol/SKILL.md, the references under skills/algol/references/, every module under skills/algol/tools/, and tests/test_ai_security.py before judging.

Today's AI-security features are the main subject:
- injectlint.py, a prompt-injection collector the gate runs on every changed file;
- the policy-review prompt's UNTRUSTED CHANGE fencing with a random per-prompt token;
- evidence anchoring, which sets aside model findings whose quoted evidence is not in the file near the cited line;
- snapshot review in changed.py and gate.py (index, head ref, or working tree) and routing of deletions;
- the Bash write guard in hooks.py;
- gate --run-policy-review, which pipes the prompt to a model command, and --code-review-output, which ingests /code-review findings.

Use this threat model. The adversary may be a compromised or misaligned coding agent that authors the change, a contributor who writes text aimed at the model reviewer, or a model reviewer whose answer is wrong or fabricated. The defender is a person who reads the gate output and records decisions.

Cover these, citing file paths and line numbers for every claim, and say for each whether an existing test covers it:

1. Bypasses. Concrete ways an adversary gets a harmful change through each control above without a finding a person would see. Give the steps an attacker would take. Include ways to defeat injectlint's patterns, escape or exploit the prompt fencing, satisfy evidence anchoring with a misleading finding or suppress a true one, make the snapshot reviewed differ from what merges, and write to a guarded path without the Bash guard noticing.
2. Self-protection. Can the agent weaken Algol itself: edit .algol/policy.toml, the compiled artifacts, the record, the events log, or the hooks, so a later review is weaker or a decision changes? Is any of that reviewed or detected?
3. Trust in model output. Where does Algol still trust a model's answer more than it should (tiers, line numbers, file names, confidence, the code-review adapter, verify.py, gauntlet input)? Where could a model's answer cause harm (path traversal, oversized output, terminal escape sequences in the printed report)?
4. Leakage. Can secrets or sensitive code reach places they should not: the record, .algol/runs/, the prompt sent to the model command, printed output, or the events log?
5. False security. Where does the output make a person believe a change was reviewed, or a risk was handled, when it was not? Consider the defender who skims the gate summary.
6. Correctness of the new code. Bugs in today's changes that an AI-security user would hit.

Then give a ranked list of at most ten fixes, most important for AI security first. For each, say what changes, which files, what attack it stops, and how much work it is (small, medium or large). Distinguish fixes Algol can make from limits it should document instead. Do not praise the project. Write plain English in complete sentences.
