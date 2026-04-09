"""Custom exceptions raised by AgentLock."""

from __future__ import annotations


class AgentLockError(Exception):
    """Base class for all AgentLock errors."""


class PolicyLoadError(AgentLockError):
    """Raised when the policy file cannot be found or read."""


class PolicyValidationError(AgentLockError):
    """Raised when the policy file content fails schema validation."""


class PathResolutionError(AgentLockError):
    """Raised when a target path cannot be safely resolved within the repo."""


class OperationDeniedError(AgentLockError):
    """Raised when an operation is denied by policy (used by callers that prefer exceptions)."""


class AuditWriteError(AgentLockError):
    """Raised when appending to the audit log fails."""
