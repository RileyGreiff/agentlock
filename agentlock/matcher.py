"""Glob-based rule matching with deterministic specificity ordering."""

from __future__ import annotations

import fnmatch
from typing import Optional

from .models import PolicyFile, Rule


def _pattern_matches(pattern: str, normalized_path: str) -> bool:
    """Match a glob pattern against a POSIX-style normalized path.

    ``**`` is treated as "match any depth"; everything else is delegated
    to :mod:`fnmatch`. We expand each ``**`` segment by trying both the
    "zero segments" and "one or more segments" forms so that
    ``src/core/**`` matches both ``src/core/auth.py`` and
    ``src/core/sub/auth.py``.
    """
    if pattern == normalized_path:
        return True

    # fnmatch handles a single ``*`` per segment well; for ``**`` we need
    # to translate it manually because fnmatch's ``*`` doesn't cross "/".
    if "**" not in pattern:
        # Constrain ``*`` to a single segment by matching segment-by-segment.
        p_parts = pattern.split("/")
        t_parts = normalized_path.split("/")
        if len(p_parts) != len(t_parts):
            return False
        return all(fnmatch.fnmatchcase(t, p) for p, t in zip(p_parts, t_parts))

    # Translate ``**`` patterns into a regex-ish fnmatch by trying both
    # the empty and non-empty expansions for each ``**``.
    return _match_with_doublestar(pattern.split("/"), normalized_path.split("/"))


def _match_with_doublestar(p_parts: list[str], t_parts: list[str]) -> bool:
    if not p_parts:
        return not t_parts
    head, *rest = p_parts
    if head == "**":
        # ``**`` consumes zero or more path segments.
        if not rest:
            return True  # trailing ** matches everything left
        for i in range(0, len(t_parts) + 1):
            if _match_with_doublestar(rest, t_parts[i:]):
                return True
        return False
    if not t_parts:
        return False
    if not fnmatch.fnmatchcase(t_parts[0], head):
        return False
    return _match_with_doublestar(rest, t_parts[1:])


def _specificity(pattern: str) -> tuple[int, int, int]:
    """Return a sort key where higher = more specific.

    Order:
    1. fewer wildcard characters
    2. more path segments
    3. longer pattern length (tie breaker)
    """
    wildcards = pattern.count("*") + pattern.count("?")
    segments = len([s for s in pattern.split("/") if s])
    return (-wildcards, segments, len(pattern))


def match_rule(policy: PolicyFile, normalized_path: str) -> Optional[Rule]:
    """Return the most-specific matching rule, or None if nothing matches."""
    matches = [r for r in policy.rules if _pattern_matches(r.path, normalized_path)]
    if not matches:
        return None
    matches.sort(key=lambda r: _specificity(r.path), reverse=True)
    return matches[0]
