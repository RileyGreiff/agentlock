"""Path resolution, normalization, and small helpers used across AgentLock."""

from __future__ import annotations

import re
from datetime import datetime, timezone
from pathlib import Path
from typing import Optional

from .constants import POLICY_FILENAME
from .errors import PathResolutionError


def find_repo_root(explicit: Optional[Path] = None) -> Path:
    """Resolve a repo root.

    If ``explicit`` is given, it must exist and is returned resolved.
    Otherwise we walk upward from the current working directory looking
    for a ``.ai-policy.yaml``. If none is found, the current working
    directory itself is returned (and policy loading will then fail with
    a clear error).
    """
    if explicit is not None:
        p = Path(explicit).resolve()
        if not p.exists() or not p.is_dir():
            raise PathResolutionError(f"repo root does not exist or is not a directory: {p}")
        return p

    cwd = Path.cwd().resolve()
    for candidate in (cwd, *cwd.parents):
        if (candidate / POLICY_FILENAME).is_file():
            return candidate
    return cwd


def normalize_target_path(repo_root: Path, target: str) -> str:
    """Normalize a target path to a repo-relative POSIX-style string.

    Rejects path-traversal attempts and absolute paths that fall outside
    the repo root.
    """
    repo_root = repo_root.resolve()
    raw = Path(target)

    if raw.is_absolute():
        candidate = raw.resolve()
    else:
        candidate = (repo_root / raw).resolve()

    try:
        rel = candidate.relative_to(repo_root)
    except ValueError as exc:
        raise PathResolutionError(
            f"path {target!r} resolves outside repo root {repo_root}"
        ) from exc

    posix = rel.as_posix()
    if posix in ("", "."):
        raise PathResolutionError("target path must refer to a file, not the repo root itself")
    if ".." in posix.split("/"):
        raise PathResolutionError(f"path traversal not allowed: {target!r}")
    return posix


def to_absolute(repo_root: Path, normalized_path: str) -> Path:
    """Convert a normalized repo-relative path back to an absolute Path."""
    return (repo_root.resolve() / normalized_path).resolve()


_SAFE_NAME_RE = re.compile(r"[^A-Za-z0-9._-]+")


def safe_patch_filename(normalized_path: str, when: Optional[datetime] = None) -> str:
    """Build a deterministic, filesystem-safe patch filename.

    Example: ``src/core/auth.py`` -> ``src_core_auth_py__20260407T160512Z.diff``
    """
    when = when or datetime.now(timezone.utc)
    flat = normalized_path.replace("/", "_").replace(".", "_")
    flat = _SAFE_NAME_RE.sub("_", flat).strip("_")
    stamp = when.strftime("%Y%m%dT%H%M%SZ")
    return f"{flat}__{stamp}.diff"


def utc_timestamp() -> str:
    """Return an ISO-8601 UTC timestamp string."""
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
