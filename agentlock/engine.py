"""Central orchestration: resolve repo, load policy, decide, act, audit."""

from __future__ import annotations

from pathlib import Path
from typing import Optional

from .audit import log_event
from .constants import (
    DECISION_ALLOWED,
    DECISION_DENIED,
    DECISION_PATCH_ONLY,
    OP_DELETE,
    OP_READ,
    OP_SUGGEST,
    OP_WRITE,
    PERM_ALLOW,
)
from .diffing import generate_patch
from .errors import (
    AgentLockError,
    AuditWriteError,
    PathResolutionError,
    PolicyLoadError,
    PolicyValidationError,
)
from .matcher import match_rule
from .models import AuditEvent, DecisionResult, PolicyFile, Rule
from .policy import load_policy
from .utils import normalize_target_path, to_absolute, utc_timestamp


def _permission_for(policy: PolicyFile, rule: Optional[Rule], op: str) -> str:
    source = rule if rule is not None else policy.default
    return getattr(source, op)


def _record(
    repo_root: Path,
    result: DecisionResult,
) -> DecisionResult:
    """Append an audit entry for ``result``; surface logging errors via .error."""
    event = AuditEvent(
        timestamp=utc_timestamp(),
        operation=result.operation,
        path=result.path,
        repo_root=str(Path(repo_root).resolve()),
        decision=result.decision,
        matched_rule=result.matched_rule,
        reason=result.reason,
        patch_file=result.patch_file,
        success=result.success,
        error=result.error,
    )
    try:
        log_event(repo_root, event)
    except AuditWriteError as exc:
        # Don't crash the workflow; annotate the result.
        prefix = f"audit log error: {exc}"
        result.error = prefix if not result.error else f"{result.error}; {prefix}"
    return result


def _prepare(
    repo_root: Path, target_path: str, operation: str
) -> tuple[Path, str, PolicyFile, Optional[Rule]]:
    repo_root = Path(repo_root).resolve()
    normalized = normalize_target_path(repo_root, target_path)
    policy = load_policy(repo_root)
    rule = match_rule(policy, normalized)
    return repo_root, normalized, policy, rule


def check_operation(repo_root: Path, target_path: str, operation: str) -> DecisionResult:
    """Compute the policy decision for an operation without performing it.

    No audit entry is written for advisory checks.
    """
    repo_root, normalized, policy, rule = _prepare(repo_root, target_path, operation)
    perm = _permission_for(policy, rule, operation)

    if operation == OP_WRITE and perm != PERM_ALLOW:
        suggest_perm = _permission_for(policy, rule, OP_SUGGEST)
        if suggest_perm == PERM_ALLOW:
            decision = DECISION_PATCH_ONLY
            reason = "write denied; suggest allowed -> would generate patch"
        else:
            decision = DECISION_DENIED
            reason = f"write={perm}, suggest={suggest_perm}"
    elif perm == PERM_ALLOW:
        decision = DECISION_ALLOWED
        reason = f"{operation}={perm}"
    else:
        decision = DECISION_DENIED
        reason = f"{operation}={perm}"

    return DecisionResult(
        operation=operation,
        path=target_path,
        normalized_path=normalized,
        decision=decision,
        matched_rule=rule.path if rule else None,
        reason=reason,
        patch_file=None,
        success=True,  # check itself never "fails" once decided
        content=None,
    )


def read_file(repo_root: Path, target_path: str) -> DecisionResult:
    repo_root, normalized, policy, rule = _prepare(repo_root, target_path, OP_READ)
    perm = _permission_for(policy, rule, OP_READ)

    if perm != PERM_ALLOW:
        result = DecisionResult(
            operation=OP_READ,
            path=target_path,
            normalized_path=normalized,
            decision=DECISION_DENIED,
            matched_rule=rule.path if rule else None,
            reason=f"read={perm}",
            success=False,
            content=None,
        )
        return _record(repo_root, result)

    target_abs = to_absolute(repo_root, normalized)
    if not target_abs.is_file():
        result = DecisionResult(
            operation=OP_READ,
            path=target_path,
            normalized_path=normalized,
            decision=DECISION_ALLOWED,
            matched_rule=rule.path if rule else None,
            reason="read=allow but file does not exist",
            success=False,
            error="file not found",
        )
        return _record(repo_root, result)

    try:
        content = target_abs.read_text(encoding="utf-8")
    except OSError as exc:
        result = DecisionResult(
            operation=OP_READ,
            path=target_path,
            normalized_path=normalized,
            decision=DECISION_ALLOWED,
            matched_rule=rule.path if rule else None,
            reason="read=allow",
            success=False,
            error=f"read failed: {exc}",
        )
        return _record(repo_root, result)

    result = DecisionResult(
        operation=OP_READ,
        path=target_path,
        normalized_path=normalized,
        decision=DECISION_ALLOWED,
        matched_rule=rule.path if rule else None,
        reason="read=allow",
        success=True,
        content=content,
    )
    return _record(repo_root, result)


def write_file(repo_root: Path, target_path: str, new_content: str) -> DecisionResult:
    repo_root, normalized, policy, rule = _prepare(repo_root, target_path, OP_WRITE)
    write_perm = _permission_for(policy, rule, OP_WRITE)
    suggest_perm = _permission_for(policy, rule, OP_SUGGEST)

    if write_perm == PERM_ALLOW:
        target_abs = to_absolute(repo_root, normalized)
        try:
            target_abs.parent.mkdir(parents=True, exist_ok=True)
            target_abs.write_text(new_content, encoding="utf-8")
        except OSError as exc:
            result = DecisionResult(
                operation=OP_WRITE,
                path=target_path,
                normalized_path=normalized,
                decision=DECISION_ALLOWED,
                matched_rule=rule.path if rule else None,
                reason="write=allow",
                success=False,
                error=f"write failed: {exc}",
            )
            return _record(repo_root, result)
        result = DecisionResult(
            operation=OP_WRITE,
            path=target_path,
            normalized_path=normalized,
            decision=DECISION_ALLOWED,
            matched_rule=rule.path if rule else None,
            reason="write=allow",
            success=True,
        )
        return _record(repo_root, result)

    if suggest_perm == PERM_ALLOW:
        # Patch-only fallback.
        target_abs = to_absolute(repo_root, normalized)
        old = target_abs.read_text(encoding="utf-8") if target_abs.is_file() else ""
        try:
            patch_path = generate_patch(repo_root, normalized, old, new_content)
        except OSError as exc:
            result = DecisionResult(
                operation=OP_WRITE,
                path=target_path,
                normalized_path=normalized,
                decision=DECISION_DENIED,
                matched_rule=rule.path if rule else None,
                reason="write denied; patch generation failed",
                success=False,
                error=f"patch generation failed: {exc}",
            )
            return _record(repo_root, result)
        rel_patch = patch_path.resolve().relative_to(repo_root.resolve()).as_posix()
        result = DecisionResult(
            operation=OP_WRITE,
            path=target_path,
            normalized_path=normalized,
            decision=DECISION_PATCH_ONLY,
            matched_rule=rule.path if rule else None,
            reason=f"write={write_perm}, suggest=allow -> patch generated",
            patch_file=rel_patch,
            success=True,
        )
        return _record(repo_root, result)

    result = DecisionResult(
        operation=OP_WRITE,
        path=target_path,
        normalized_path=normalized,
        decision=DECISION_DENIED,
        matched_rule=rule.path if rule else None,
        reason=f"write={write_perm}, suggest={suggest_perm}",
        success=False,
    )
    return _record(repo_root, result)


def suggest_patch(repo_root: Path, target_path: str, new_content: str) -> DecisionResult:
    repo_root, normalized, policy, rule = _prepare(repo_root, target_path, OP_SUGGEST)
    perm = _permission_for(policy, rule, OP_SUGGEST)

    if perm != PERM_ALLOW:
        result = DecisionResult(
            operation=OP_SUGGEST,
            path=target_path,
            normalized_path=normalized,
            decision=DECISION_DENIED,
            matched_rule=rule.path if rule else None,
            reason=f"suggest={perm}",
            success=False,
        )
        return _record(repo_root, result)

    target_abs = to_absolute(repo_root, normalized)
    old = target_abs.read_text(encoding="utf-8") if target_abs.is_file() else ""
    try:
        patch_path = generate_patch(repo_root, normalized, old, new_content)
    except OSError as exc:
        result = DecisionResult(
            operation=OP_SUGGEST,
            path=target_path,
            normalized_path=normalized,
            decision=DECISION_DENIED,
            matched_rule=rule.path if rule else None,
            reason="suggest allowed but patch generation failed",
            success=False,
            error=f"patch generation failed: {exc}",
        )
        return _record(repo_root, result)
    rel_patch = patch_path.resolve().relative_to(repo_root.resolve()).as_posix()
    result = DecisionResult(
        operation=OP_SUGGEST,
        path=target_path,
        normalized_path=normalized,
        decision=DECISION_PATCH_ONLY,
        matched_rule=rule.path if rule else None,
        reason="suggest=allow -> patch generated",
        patch_file=rel_patch,
        success=True,
    )
    return _record(repo_root, result)


def delete_file(repo_root: Path, target_path: str) -> DecisionResult:
    repo_root, normalized, policy, rule = _prepare(repo_root, target_path, OP_DELETE)
    perm = _permission_for(policy, rule, OP_DELETE)

    if perm != PERM_ALLOW:
        result = DecisionResult(
            operation=OP_DELETE,
            path=target_path,
            normalized_path=normalized,
            decision=DECISION_DENIED,
            matched_rule=rule.path if rule else None,
            reason=f"delete={perm}",
            success=False,
        )
        return _record(repo_root, result)

    target_abs = to_absolute(repo_root, normalized)
    if not target_abs.exists():
        result = DecisionResult(
            operation=OP_DELETE,
            path=target_path,
            normalized_path=normalized,
            decision=DECISION_ALLOWED,
            matched_rule=rule.path if rule else None,
            reason="delete=allow but file does not exist",
            success=False,
            error="file not found",
        )
        return _record(repo_root, result)

    try:
        target_abs.unlink()
    except OSError as exc:
        result = DecisionResult(
            operation=OP_DELETE,
            path=target_path,
            normalized_path=normalized,
            decision=DECISION_ALLOWED,
            matched_rule=rule.path if rule else None,
            reason="delete=allow",
            success=False,
            error=f"delete failed: {exc}",
        )
        return _record(repo_root, result)

    result = DecisionResult(
        operation=OP_DELETE,
        path=target_path,
        normalized_path=normalized,
        decision=DECISION_ALLOWED,
        matched_rule=rule.path if rule else None,
        reason="delete=allow",
        success=True,
    )
    return _record(repo_root, result)


# Re-export common errors so callers can `from agentlock.engine import ...`.
__all__ = [
    "check_operation",
    "read_file",
    "write_file",
    "suggest_patch",
    "delete_file",
    "AgentLockError",
    "PolicyLoadError",
    "PolicyValidationError",
    "PathResolutionError",
]
