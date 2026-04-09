"""Centralized filenames, defaults, and enumerations for AgentLock."""

from __future__ import annotations

POLICY_FILENAME = ".ai-policy.yaml"
INTERNAL_DIR = ".agentlock"
PATCH_DIR = ".agentlock/patches"
AUDIT_LOG = ".agentlock/audit.jsonl"

# Operations supported by the policy engine.
OP_READ = "read"
OP_WRITE = "write"
OP_DELETE = "delete"
OP_SUGGEST = "suggest"
ALLOWED_OPS = (OP_READ, OP_WRITE, OP_DELETE, OP_SUGGEST)

# Permission values.
PERM_ALLOW = "allow"
PERM_DENY = "deny"
PERMISSION_VALUES = (PERM_ALLOW, PERM_DENY)

# Decision outcomes returned to callers.
DECISION_ALLOWED = "allowed"
DECISION_DENIED = "denied"
DECISION_PATCH_ONLY = "patch_only"
