# Roadmap

AgentLock is intentionally an MVP. It is an *application-layer* gateway:
it only protects files when the agent goes through `agentlock`. The items
below are the harder gates we'd want before calling this a real security
product.

## Near term

- **Explicit override tokens** — denied operations could carry a one-shot
  token (signed, scoped) that a human issues out-of-band. The engine
  verifies and consumes the token, allowing a single bypass.
- **Human-approval workflow** — `patch_only` results queue into an
  approval list; an approver tool merges the patch atomically and writes
  an "approved by" audit entry.
- **Protected policy changes** — even though `.ai-policy.yaml` is denied
  by default, the file is still writable directly from disk. A signed
  policy file (detached signature, verified on load) would close that.
- **Staging workspace** — instead of writing the target file, every
  allowed write goes to a shadow directory, and a separate "promote"
  step (with diff review) moves it into place.

## Medium term

- **Restricted service account** — run the agent under an OS user that
  literally lacks write permission on protected paths, so bypassing
  AgentLock fails at the syscall layer.
- **OS ACL integration** — set platform ACLs (POSIX, NTFS) at install
  time so the kernel enforces what the policy says.
- **Broker architecture** — a small long-lived process owns the
  protected paths; the agent talks to it over a Unix socket / named pipe.
  The broker is the only thing with write access.

## Long term

- **Virtual filesystem / FUSE** — mount the repo through a FUSE driver
  that consults the policy on every syscall. Now bypass requires
  unmounting.
- **Signed approvals and policy updates** — every approval, every
  policy edit, every patch promotion is a signed event in an
  append-only log; the agent never writes anything that isn't traceable
  to a human-held key.

## Non-goals (for now)

- Network service / cloud control plane
- Multi-tenant or multi-repo orchestration
- GUI
- Database-backed audit log (JSONL is enough for an MVP)
