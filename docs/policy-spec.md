# Policy Specification

The policy file is `.ai-policy.yaml` at the repo root.

## Schema

```yaml
version: 1                # required, integer >= 1

default:                  # required; used when no rule matches
  read:    allow|deny
  write:   allow|deny
  delete:  allow|deny
  suggest: allow|deny

rules:                    # optional list of rules; longest-specific match wins
  - path: "<glob>"
    read:    allow|deny
    write:   allow|deny
    delete:  allow|deny
    suggest: allow|deny
```

Permission values must be exactly `allow` or `deny`. Anything else raises
`PolicyValidationError` at load time.

## Path patterns

Paths are matched against repo-relative POSIX strings. Supported syntax:

- exact: `.ai-policy.yaml`
- single segment glob: `docs/*.md` (matches `docs/notes.md`, not `docs/sub/notes.md`)
- recursive: `src/core/**` (matches `src/core/auth.py` and `src/core/sub/auth.py`)
- mixed: `src/**/test_*.py`

`*` does not cross `/`. Use `**` for recursive matches.

## Specificity

When more than one rule matches, the one with the highest specificity is
chosen. Specificity key (descending):

1. fewer wildcard characters (`*`, `?`)
2. more path segments
3. longer pattern length (tie-breaker)

This makes `src/core/**` win over `src/**` for `src/core/auth.py`, and an
exact literal always beats any glob touching the same path.

## Decision rules

| op | when permission is `allow` | when permission is `deny` |
|---|---|---|
| `read` | return file contents | denied; no content |
| `write` | overwrite the file | if `suggest=allow` → patch_only; else denied |
| `suggest` | patch file generated under `.agentlock/patches/` | denied |
| `delete` | file is unlinked | denied |

`patch_only` is only reachable from a `write` (when write is denied but
suggest is allowed) or from an explicit `suggest`.

## Self-protection (recommended defaults)

The shipped sample policy includes two self-protection rules:

```yaml
- path: ".ai-policy.yaml"
  read: allow
  write: deny
  delete: deny
  suggest: deny

- path: ".agentlock/**"
  read: deny
  write: deny
  delete: deny
  suggest: deny
```

The first prevents AgentLock from being used to rewrite its own rules. The
second hides the audit log and patch directory from the agent. These are
**enforced by policy**, not hard-coded into the engine; if you remove
them, the protections are gone.

## Errors

| error | when |
|---|---|
| `PolicyLoadError` | file missing, unreadable, or YAML is malformed |
| `PolicyValidationError` | schema invalid (bad permission value, wrong shape) |
| `PathResolutionError` | target path escapes the repo, or uses `..` |
