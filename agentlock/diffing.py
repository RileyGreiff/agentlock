"""Unified-diff patch generation for suggested edits."""

from __future__ import annotations

import difflib
from pathlib import Path

from .constants import PATCH_DIR
from .utils import safe_patch_filename, to_absolute


def generate_patch(
    repo_root: Path,
    normalized_path: str,
    old_content: str,
    new_content: str,
) -> Path:
    """Write a unified diff patch under ``.agentlock/patches/`` and return its path.

    If ``old_content`` is empty, the diff is generated as a new-file diff.
    """
    repo_root = Path(repo_root).resolve()
    target_abs = to_absolute(repo_root, normalized_path)
    fromfile = f"a/{normalized_path}" if target_abs.exists() else "/dev/null"
    tofile = f"b/{normalized_path}"

    old_lines = old_content.splitlines(keepends=True)
    new_lines = new_content.splitlines(keepends=True)
    diff_iter = difflib.unified_diff(
        old_lines,
        new_lines,
        fromfile=fromfile,
        tofile=tofile,
        lineterm="\n",
    )
    diff_text = "".join(diff_iter)
    if diff_text and not diff_text.endswith("\n"):
        diff_text += "\n"

    patch_dir = repo_root / PATCH_DIR
    patch_dir.mkdir(parents=True, exist_ok=True)
    patch_path = patch_dir / safe_patch_filename(normalized_path)

    # If two patches are generated within the same second for the same
    # path, the timestamp-based filename can collide. Append a counter.
    if patch_path.exists():
        i = 1
        while True:
            alt = patch_path.with_name(patch_path.stem + f"_{i}" + patch_path.suffix)
            if not alt.exists():
                patch_path = alt
                break
            i += 1

    patch_path.write_text(diff_text, encoding="utf-8")
    return patch_path
