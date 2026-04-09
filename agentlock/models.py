"""Pydantic models for policy, decisions, and audit events."""

from __future__ import annotations

from typing import Literal, Optional

from pydantic import BaseModel, Field, field_validator

from .constants import (
    ALLOWED_OPS,
    DECISION_ALLOWED,
    DECISION_DENIED,
    DECISION_PATCH_ONLY,
    PERMISSION_VALUES,
)

Permission = Literal["allow", "deny"]
Operation = Literal["read", "write", "delete", "suggest"]
Decision = Literal["allowed", "denied", "patch_only"]


class Rule(BaseModel):
    """A single policy rule for a path glob."""

    path: str
    read: Permission = "deny"
    write: Permission = "deny"
    delete: Permission = "deny"
    suggest: Permission = "deny"

    @field_validator("read", "write", "delete", "suggest")
    @classmethod
    def _check_perm(cls, v: str) -> str:
        if v not in PERMISSION_VALUES:
            raise ValueError(f"permission must be one of {PERMISSION_VALUES}, got {v!r}")
        return v


class DefaultPolicy(BaseModel):
    """Fallback permissions when no rule matches."""

    read: Permission = "deny"
    write: Permission = "deny"
    delete: Permission = "deny"
    suggest: Permission = "deny"

    @field_validator("read", "write", "delete", "suggest")
    @classmethod
    def _check_perm(cls, v: str) -> str:
        if v not in PERMISSION_VALUES:
            raise ValueError(f"permission must be one of {PERMISSION_VALUES}, got {v!r}")
        return v


class PolicyFile(BaseModel):
    """Top-level policy document loaded from .ai-policy.yaml."""

    version: int = Field(..., ge=1)
    default: DefaultPolicy
    rules: list[Rule] = Field(default_factory=list)


class DecisionResult(BaseModel):
    """Structured result returned by all engine operations."""

    operation: Operation
    path: str
    normalized_path: str
    decision: Decision
    matched_rule: Optional[str] = None
    reason: str
    patch_file: Optional[str] = None
    success: bool
    content: Optional[str] = None
    error: Optional[str] = None

    @field_validator("operation")
    @classmethod
    def _check_op(cls, v: str) -> str:
        if v not in ALLOWED_OPS:
            raise ValueError(f"operation must be one of {ALLOWED_OPS}, got {v!r}")
        return v

    @field_validator("decision")
    @classmethod
    def _check_decision(cls, v: str) -> str:
        if v not in (DECISION_ALLOWED, DECISION_DENIED, DECISION_PATCH_ONLY):
            raise ValueError(f"invalid decision {v!r}")
        return v


class AuditEvent(BaseModel):
    """One append-only audit log entry."""

    timestamp: str
    operation: str
    path: str
    repo_root: str
    decision: str
    matched_rule: Optional[str] = None
    reason: str
    patch_file: Optional[str] = None
    success: bool
    error: Optional[str] = None
