# Architecture

AgentLock is a thin synchronous library plus a Typer CLI. There is no
daemon, no service, no IPC. Every command is a single Python process that
loads the policy file, makes one decision, and exits.

## Modules

```
cli.py        ──▶ engine.py ──┬─▶ utils.py    (path safety, repo root, timestamps)
                              ├─▶ policy.py   (YAML load + pydantic validation)
                              ├─▶ matcher.py  (glob match + specificity)
                              ├─▶ diffing.py  (unified diff → .agentlock/patches/)
                              └─▶ audit.py    (append JSONL → .agentlock/audit.jsonl)
                                       ▲
                                       │
                                  models.py   (Rule, PolicyFile, DecisionResult, AuditEvent)
                                  errors.py   (typed exceptions)
                                  constants.py
```

## Per-operation flow

1. **Resolve** — `engine._prepare()` resolves the repo root, normalizes the
   target path to a POSIX repo-relative string, and rejects path traversal
   or out-of-repo absolutes.
2. **Load** — `policy.load_policy()` reads `.ai-policy.yaml` and returns a
   validated `PolicyFile`. Malformed YAML or invalid permissions raise
   typed errors.
3. **Match** — `matcher.match_rule()` returns the most-specific matching
   `Rule` (or `None`, in which case `policy.default` is used).
4. **Decide** — the operation-specific function in `engine.py` consults the
   relevant permission(s) and returns a `DecisionResult` with one of
   `allowed | denied | patch_only`.
5. **Act** — for `allowed`: read/write/delete the file. For `patch_only`:
   call `diffing.generate_patch()` and record the resulting path. For
   `denied`: do nothing to the filesystem.
6. **Audit** — every engine call (except `check_operation`) appends one
   `AuditEvent` to `.agentlock/audit.jsonl`. If audit logging itself fails,
   the result is annotated and returned anyway — the workflow is not
   crashed by a logging failure.

## Decision semantics

| op | decision logic |
|---|---|
| `read` | `read=allow` → return contents; else denied. Content is `None` on deny. |
| `write` | `write=allow` → overwrite; else if `suggest=allow` → patch_only; else denied. |
| `suggest` | `suggest=allow` → patch_only; else denied. Never modifies the file. |
| `delete` | `delete=allow` → unlink; else denied. |

## Specificity

When multiple rules match a path, the one with the highest specificity
wins. The key is `(−wildcard_count, segment_count, pattern_length)`, sorted
descending. So:

- `src/core/**` beats `src/**` (more segments)
- `.ai-policy.yaml` (literal) beats any glob touching it (zero wildcards)
- ties break on raw pattern length

## Path safety

`utils.normalize_target_path()` is the only place that converts a
caller-supplied path into something the engine acts on. It:

- resolves both the repo root and the target with `Path.resolve()`
- requires the resolved target to be inside the resolved repo root
- emits POSIX-style separators
- rejects `..` segments and bare-repo references

Anything else raises `PathResolutionError`, which the CLI surfaces with
exit code 4.

## Files written by the engine

- `<repo>/.agentlock/audit.jsonl` — append-only audit log
- `<repo>/.agentlock/patches/<safe>__<utc>.diff` — generated patches

Both are created lazily on first use. Both are denied by the default
shipped policy via the `.agentlock/**` rule, so the agent cannot read them
back through AgentLock.
