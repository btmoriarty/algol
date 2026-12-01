# algol: handoff, start here

Read this before doing anything in this repo. Every path is absolute, and every section is dated.

## Where things stand (2026-12-01)

- Algol is public at github.com/btmoriarty/algol, tagged v0.16.0. The last commit is 7c08606, from 2026-11-10.
- The six-item complement roadmap shipped across v0.11.0 to v0.16.0: SARIF ingest, the per-change gate, the silent floor, the starter policy, the raise-to-verified loop, and copy-pasteable commands.
- The suite has 210 test functions under /Users/moriarty/code/algol/tests.
- Nobody outside Brian uses it yet. The repository had 0 stars and 0 forks when checked on 2026-12-01.
- /Users/moriarty/code/algol/docs/explainer/ is untracked and has not been reviewed.
- On 2026-12-01 Brian decided to keep Algol off the M3 Fellowship CV until it has a real-use write-up. He started this round of work to improve its operational utility.

## References

- /Users/moriarty/code/algol/README.md is the public entry point.
- /Users/moriarty/code/algol/docs/OVERVIEW.md and /Users/moriarty/code/algol/docs/DESIGN.md explain what Algol does and why.
- /Users/moriarty/code/algol/docs/WALKTHROUGH.md and /Users/moriarty/code/algol/docs/CHEATSHEET.md are the user-facing how-to.
- /Users/moriarty/code/algol/CHANGELOG.md records each release.
- /Users/moriarty/code/algol/RELEASING.md describes the release steps.

## Decisions already made (do not relitigate without Brian)

- 2026-08-01: Algol is a complement to review tools. Never describe it as finding more bugs. See the memory algol-repo-facts.
- CI rebuilds and commits algol.skill on every push to master, so feature commits never include algol.skill.
- Render the cheatsheet only after a batch of changes is tested. See the memory algol-doc-maintenance.
- 2026-12-01: Algol stays off resumes and CVs until a write-up shows it working on a real repository over several weeks.

## Open, to pick up here

1. Codex review for operational utility. The report is saved at /Users/moriarty/code/algol/docs/reviews/codex_operational_2026-12-01.md (af83eb5). Its verdict is that a team should not adopt Algol for daily review yet. Three first-run barriers were fixed before it finished (026534f). Done means Brian has picked which of its ten ranked improvements to fix.
2. Make the fixes Brian picks, with tests. Done means the suite passes and the changelog records them.
3. Run Algol on a real repository for several weeks and write it up. Done means the write-up shows a decision the record kept, or a finding held at the right strength.
4. Decide whether /Users/moriarty/code/algol/docs/explainer/ is kept, committed or deleted.

## Working mirror

- The GitHub remote is origin. Brian runs git push.
- The skill loads through the symlink at /Users/moriarty/.claude/skills/algol.
