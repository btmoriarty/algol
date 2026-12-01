# Hooks

Two Claude Code hooks let a mechanical check run whether the model remembers or
not. Both are non-modifying: they never edit a file, so they never fire a
system-reminder diff back into the context. A formatter-style hook that rewrites
files is the context-bloat trap this avoids (A17); any auto-fix runs between
sessions, not in a hook.

Tool: `skills/algol/tools/hooks.py`. Example wiring: `hooks.example.json`
alongside it.

## pretooluse: the guard

Before a write (Write, Edit, MultiEdit, NotebookEdit), the guard checks the
target path against the policy's undo-cost classes in the compiled
`routing.json`. A write to an irreversible path warns and recommends the deep
tier. This is the concrete enforcement point for reversibility routing (A13).

It advises by default: the warning reaches Claude as
`hookSpecificOutput.additionalContext`, with no permission decision, so the
user's own permission settings still apply. Set `ALGOL_GUARD_BLOCK=1` to make it
deny the write instead (`permissionDecision: deny`, with the reason Claude sees).
It prints nothing when the write is allowed.

The repo root is `$CLAUDE_PROJECT_DIR`, which Claude Code sets for hooks, or the
working directory. The guard reads `<root>/.algol/compiled/routing.json` unless
`ALGOL_ROUTING` points elsewhere, and says on stderr (visible in the hook debug log) when that file is missing. Claude Code passes absolute file paths;
the guard makes each one relative to the root before matching the policy's
repo-relative globs, and a path outside the repo never matches.

The guard also reads Bash commands, since an agent can write through the shell
as easily as through Write. It finds redirection targets, the file arguments of
tee, rm, mv, truncate, touch and chmod, the destination of cp, files edited in
place by sed -i or perl -i, dd of=, and git rm, mv, checkout and restore. A
directory target such as `rm -rf db/` is checked as if a file inside it were
written. This is best effort: it does not evaluate variables, subshell output,
or scripts the command runs. Add `Bash` to the PreToolUse matcher to use it.

## posttooluse: the reporter

After a write, it runs the deterministic collectors the compiled policy scopes
to the touched file (both, when there is no compiled policy) and returns concise
counts plus at most a few rows to Claude as `additionalContext`. It prints
nothing when the file is clean. It reports and
does not gate, and it does not modify the file. The row cap keeps the output
small on purpose.

## Wiring

`hooks.example.json` shows the PreToolUse and PostToolUse entries. Copy it into
your Claude Code hooks config and adjust the paths to your layout. The decision
and report logic are pure functions (`guard_decision`, `collect_report`), so they
are tested directly; the CLI is a thin stdin/stdout adapter that prints
`hookSpecificOutput` JSON and exits 0, per the current Claude Code hook contract.

## The floor

The guard advises unless you opt into blocking; the reporter never gates. Neither
hook edits a file. Enforcement of an irreversible op is the one place Algol will
stop an action before it runs, and even that is opt-in.
