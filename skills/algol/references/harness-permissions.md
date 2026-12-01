# Harness permissions

Algol's write guard (`hooks.py`) is a hook, and a hook advises. An agent that runs
a script can write a guarded file without the guard seeing it. Claude Code's
permission rules and its Bash sandbox are enforced by the harness itself, so
`tools/permissions.py` turns the policy into those settings.

## What it generates

- Each undo-cost path becomes an `Edit(...)` rule, under `ask` by default (the
  person approves each agent edit there) or `deny` with `--mode deny`. Claude
  Code applies Edit rules to every built-in file-editing tool, and to Bash
  commands it can parse, such as redirections, `sed` and `tee`. It does not apply
  them to a script that opens files itself.
- `.algol/policy.toml`, `.algol/compiled/`, `.algol/record.json`,
  `.algol/events.jsonl` and `.algol/allowed_signers` are always `deny` for the
  agent's edit tools. Claude Code also protects its own settings, hooks, skills
  and agents.
- With `--sandbox`, the sandbox is enabled and `sandbox.filesystem.denyWrite`
  lists the paths, which the OS-level sandbox enforces for every Bash command and
  its subprocesses. A glob with a wildcard before its first directory, such as
  `**/migrations/**`, cannot be written as a sandbox path, so the tool lists the
  matching paths that exist now and says so. Paths created later are covered by
  the Edit rules alone; rerun the tool after adding them. The sandbox paths are
  absolute, so a generated sandbox section belongs in `.claude/settings.local.json`
  on each machine rather than in a committed file.

Rules carry a leading `/`, which Claude Code reads as the project root in project
settings, so `db/**` matches only the top-level `db/` directory. A deny rule from
any settings file wins over an allow from any other, so a project or local file
cannot undo these rules.

With `--sandbox`, `allowUnsandboxedCommands` is set to false, so a command
cannot ask to run outside the sandbox, and the decision log and
`allowed_signers` are sandbox `denyWrite` paths too. The record is not, because
the gate writes it when it runs in the sandbox.

`--audit` compares the effective project settings (and `--user-settings`) with
what the policy needs: every expected deny or ask rule, the sandbox on,
unsandboxed commands off, the default mode not `bypassPermissions`, and each
enabled MCP server named for review. It exits 3 on any gap.

## Usage

```
python skills/algol/tools/permissions.py --policy .algol/policy.toml
python skills/algol/tools/permissions.py --policy .algol/policy.toml --write .claude/settings.json
python skills/algol/tools/permissions.py --policy .algol/policy.toml --mode deny --sandbox --write .claude/settings.local.json
```

Without `--write` it prints the settings JSON. With `--write` it merges into the
file, keeping every rule already there.

## What it does not cover

Permission rules bind the agent inside Claude Code. They do not bind a person, a
CI job, or an agent running under another harness, and `bypassPermissions` mode
turns them off. Set `permissions.defaultMode` in user or managed settings if the
mode itself must not change.
