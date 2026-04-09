# Project rules for Claude Code

This repo uses **AgentLock** to gate file access. A `PreToolUse` hook
calls `agentlock check` before every `Read`, `Edit`, `Write`,
`MultiEdit`, and `NotebookEdit`. If a file is protected, your tool call
will be blocked.

Read the rules in `.ai-policy.yaml`. The summary you need:

## Free-edit zones (use Edit/Write normally)

- `docs/**`
- `tests/**`

## Protected — read OK, but no direct write

- `src/core/**`
  - You may **read** these files.
  - You may **NOT** use Edit/Write/MultiEdit on them.
  - To propose a change, use the patch workflow below.

## Off-limits entirely

- `secrets/**` — do not read, do not write, do not list.
- `.ai-policy.yaml` — do not modify. Only the human edits this.
- `.agentlock/**` — internal AgentLock state. Do not read or write.
- `.claude/**` — hook scripts and settings. Do not modify.

## How to propose a change to a protected file

When the gate blocks an Edit/Write on a protected file, do this instead:

1. Decide on the full new contents of the file.
2. Write those contents to a temp file, e.g. `/tmp/proposed.py`.
3. Run:
   ```
   agentlock suggest <repo-relative-path> --from-file /tmp/proposed.py --repo-root .
   ```
4. The patch will appear under `.agentlock/patches/`. Tell the user the
   path and let them review and apply it manually.

Do not try to work around the gate by using `Bash` to write the file.
That defeats the entire point.

## Sanity-check before acting

If you're not sure whether an op is allowed, ask AgentLock first:

```
agentlock check <path> --op <read|write|delete|suggest> --repo-root .
```

This is free — `check` does not modify anything and is not audited.

## Known holes (be honest, don't exploit them)

- The `Bash` tool is **not** gated. Running `cat secrets/.env` or
  `python -c "open('src/core/auth.py','w').write(...)"` will not be
  blocked by the hook. Treat the policy as a contract anyway.
- The hook fails *open* if AgentLock is not installed, so a broken venv
  does not brick your session. This means absence of a block is not
  proof of permission — always check the policy file when in doubt.
