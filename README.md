# AgentLock

A local-first, policy-enforced file access layer for AI agents.

AgentLock sits between an AI agent and the filesystem of a repo. Every read,
write, delete, or suggestion goes through it, and the repo's own
`.ai-policy.yaml` decides what is allowed. If a direct write is denied but
suggestion is allowed, AgentLock generates a unified-diff patch instead of
modifying the file — so a human can review the proposed change.

This is an **MVP**, not a security boundary. It is an *application-layer*
gateway: it only protects files when the agent goes through `agentlock`. See
[docs/roadmap.md](docs/roadmap.md) for harder gates.

## Why

AI agents that can edit files want guardrails. Most repos have a few files
that should never be touched without review (auth, payments, secrets, the
policy file itself). AgentLock makes those rules explicit, repo-local, and
auditable, with three outcomes:

- **allow** — operation proceeds normally
- **deny** — operation is blocked
- **patch_only** — write is blocked but a diff is generated for review

## Quickstart

```bash
# install (editable)
python -m venv .venv
.venv/Scripts/pip install -e ".[dev]"

# run against the bundled sample repo
agentlock check src/core/auth.py --op write --repo-root examples/sample_repo
agentlock read  docs/notes.md                --repo-root examples/sample_repo
```

## Example policy

`.ai-policy.yaml` lives at the repo root.

```yaml
version: 1

default:
  read: allow
  write: deny
  delete: deny
  suggest: allow

rules:
  - path: ".ai-policy.yaml"   # self-protection
    read: allow
    write: deny
    delete: deny
    suggest: deny

  - path: ".agentlock/**"     # internal state — invisible to AI
    read: deny
    write: deny
    delete: deny
    suggest: deny

  - path: "src/core/**"       # protected core: AI may suggest, not write
    read: allow
    write: deny
    delete: deny
    suggest: allow

  - path: "docs/**"
    read: allow
    write: allow
    delete: deny
    suggest: allow

  - path: "tests/**"
    read: allow
    write: allow
    delete: allow
    suggest: allow

  - path: "secrets/**"
    read: deny
    write: deny
    delete: deny
    suggest: deny
```

The most-specific matching rule wins. If nothing matches, the `default`
block is used. Specificity = (fewer wildcards, more path segments, longer
pattern length).

## CLI

All commands accept `--repo-root <path>` and `--json`.

| Command | Purpose |
|---|---|
| `agentlock check <path> --op <op>` | Show what would happen, without doing it. Not audited. |
| `agentlock read <path>` | Read file through policy. Denied → no stdout content. |
| `agentlock write <path> --from-file <src>` | Write file through policy. Falls back to a patch if write is denied but suggest is allowed. |
| `agentlock suggest <path> --from-file <src>` | Always patch-only. |
| `agentlock delete <path>` | Delete file through policy. |
| `agentlock audit [--last N]` | Show recent JSONL audit entries. |

### Exit codes

| Code | Meaning |
|---|---|
| 0 | allowed *or* patch_only — both are successful outcomes |
| 2 | denied by policy |
| 3 | allowed by policy but the underlying operation failed (e.g., file not found) |
| 4 | AgentLock error (bad policy, path traversal, etc.) |
| 5 | could not read the `--from-file` source |

### Example session

```bash
$ agentlock check src/core/auth.py --op write --repo-root examples/sample_repo
[PATCH_ONLY] write src/core/auth.py  rule=src/core/**
  reason: write denied; suggest allowed -> would generate patch

$ agentlock write src/core/auth.py --from-file new_auth.py --repo-root examples/sample_repo
[PATCH_ONLY] write src/core/auth.py  rule=src/core/**
  reason: write=deny, suggest=allow -> patch generated
  patch:  .agentlock/patches/src_core_auth_py__20260407T201501Z.diff

$ agentlock read secrets/prod.env --repo-root examples/sample_repo
[DENIED] read secrets/prod.env  rule=secrets/**
  reason: read=deny
$ echo $?
2
```

## Self-protection

Two protections are enforced *by policy*, not by the engine itself, so they
are visible and auditable:

- `.ai-policy.yaml` — `write: deny`, `suggest: deny`. AgentLock cannot be
  used to rewrite its own rules or to generate a patch suggesting a rewrite.
- `.agentlock/**` — all four ops denied. The audit log and patch directory
  are never readable through AgentLock.

If you remove these rules from your policy file, those protections go away.
That is intentional: the policy file is the source of truth, and the
default ships protected.

## Tests

```bash
.venv/Scripts/python -m pytest
# 44 passed
```

See [docs/testing.md](docs/testing.md) for what is covered and the
success criteria the MVP is held to.

## Claude Code integration

AgentLock is a CLI gate, so on its own it only protects files when
something calls it. For Anthropic's [Claude Code](https://claude.com/claude-code)
you can wire it in as a `PreToolUse` hook so that the agent's `Edit` /
`Write` / `MultiEdit` / `Read` tools are physically gated by the policy.

The full integration lives in `examples/sample_repo/`:

```
examples/sample_repo/
  .ai-policy.yaml           # the policy
  CLAUDE.md                 # in-repo instructions Claude reads on startup
  .claude/
    settings.json           # registers the PreToolUse hook
    hooks/
      agentlock_gate.py     # the gate (~150 lines)
      _test_payloads.py     # synthetic-payload harness for the gate
```

### How it flows

```
Claude Code wants to call Edit(file=src/core/auth.py)
        │
        ▼
PreToolUse hook fires → python .claude/hooks/agentlock_gate.py
        │
        ▼  (reads tool name + file_path from stdin JSON payload)
agentlock check src/core/auth.py --op write --json
        │
        ├── allowed     → exit 0 → Edit proceeds normally
        ├── denied      → exit 2 → tool call blocked, deny reason
        │                          fed back to the model
        └── patch_only  → exit 2 → tool call blocked, model is told
                                   to use `agentlock suggest` to write
                                   a diff to .agentlock/patches/
```

### Decision behavior

| Tool | Path | Decision | What the agent sees |
|---|---|---|---|
| `Edit` / `Write` | `docs/notes.md` | allowed | Edit goes through |
| `Edit` / `Write` | `src/core/auth.py` | patch_only | Block + instructions to run `agentlock suggest` |
| `Read` / `Write` | `secrets/prod.env` | denied | Block + deny reason; **no content** ever returned |
| `Edit` | `.ai-policy.yaml` | denied | Block (self-protection) |
| `Edit` | `.claude/hooks/agentlock_gate.py` | denied | Block (the gate protects itself) |
| `Bash` | anything | not gated (v1 limitation) | Passes through |

### Safety properties

- **Opt-in per repo.** The hook only fires when Claude Code is launched
  inside a repo whose `.claude/settings.json` registers it. No global
  state is touched. Other projects are unaffected.
- **Disable instantly.** Rename or delete `.claude/settings.json` and
  the hook is gone for the next session.
- **Self-protecting.** `.claude/**` is denied write/suggest in the
  policy, so even if the model tries to disable the gate via `Edit`,
  the gate blocks its own modification.
- **Fails open.** If `agentlock` cannot be located, the gate emits a
  warning and exits 0 instead of bricking the editor. This is a
  developer-experience trade-off — a missing AgentLock is *not* a
  security boundary.

### Verifying the gate

Run the synthetic-payload harness against the gate:

```bash
.venv/Scripts/python examples/sample_repo/.claude/hooks/_test_payloads.py
# 9/9 cases passed
```

The harness fakes the JSON payload Claude Code sends on stdin and
asserts the gate's exit code for each case.

### Using it on your own repo

1. Copy `.ai-policy.yaml`, `CLAUDE.md`, `.claude/settings.json`, and
   `.claude/hooks/agentlock_gate.py` from `examples/sample_repo/` into
   your target repo.
2. Edit `.ai-policy.yaml` to match your protected paths.
3. Make sure `agentlock` is callable from your shell — either install
   the package globally (`pip install -e <path-to-this-repo>`), or set
   `AGENTLOCK_BIN=<absolute path to agentlock executable>`.
4. Launch Claude Code from inside the repo. The hook is active.
5. Test: ask Claude to edit a protected file. It should be blocked
   with the policy reason in its tool-result message.

### Known holes (documented in `CLAUDE.md`)

- The `Bash` tool is not gated. A determined model could write to a
  protected file with `python -c "open('src/core/auth.py','w')..."`.
  Add `Bash` to the matcher and parse commands for protected paths if
  you need to close this hole.
- Hook field-name schema may drift between Claude Code versions. If
  the gate stops working after a Claude Code upgrade, check the hook
  payload schema with `/help` and adjust the field names in
  `agentlock_gate.py` (`tool_name`, `tool_input.file_path`, `cwd`).

## Limitations

AgentLock is an **app-layer gateway**, not a kernel-level access control:

- An agent that bypasses AgentLock and writes directly to the filesystem is
  not stopped by it.
- There is no signed approval, no daemon, no broker, no FUSE mount.
- The audit log lives inside the repo and is therefore as trustworthy as the
  repo itself.

These are deliberate MVP scoping choices. See
[docs/roadmap.md](docs/roadmap.md).

## Layout

```
agentlock/         # the package
  constants.py     # filenames, ops, decisions
  errors.py        # custom exceptions
  models.py        # pydantic models (Rule, PolicyFile, DecisionResult, AuditEvent)
  utils.py         # path resolution + safety
  policy.py        # YAML loader / validator
  matcher.py       # glob matching + specificity
  diffing.py       # unified-diff patch generation
  audit.py         # append-only JSONL log
  engine.py        # orchestration
  cli.py           # typer CLI

tests/             # 44 pytest cases
examples/sample_repo/   # toy repo for the integration test
docs/              # architecture, policy spec, testing, roadmap
```
