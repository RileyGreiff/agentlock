"""Append-only JSONL audit log."""

from __future__ import annotations

import json
from pathlib import Path

from .constants import AUDIT_LOG, INTERNAL_DIR
from .errors import AuditWriteError
from .models import AuditEvent


def log_event(repo_root: Path, event: AuditEvent) -> None:
    """Append an audit event as one JSON line.

    Raises :class:`AuditWriteError` on failure. The engine catches this and
    surfaces it via the result object instead of crashing the workflow.
    """
    repo_root = Path(repo_root).resolve()
    (repo_root / INTERNAL_DIR).mkdir(parents=True, exist_ok=True)
    log_path = repo_root / AUDIT_LOG
    line = json.dumps(event.model_dump(), separators=(",", ":"), ensure_ascii=False)
    try:
        with log_path.open("a", encoding="utf-8") as fh:
            fh.write(line + "\n")
    except OSError as exc:
        raise AuditWriteError(f"failed to write audit log {log_path}: {exc}") from exc


def read_last_events(repo_root: Path, last: int) -> list[dict]:
    """Return the last ``last`` events from the audit log as dicts.

    Lines that fail to parse are skipped silently.
    """
    repo_root = Path(repo_root).resolve()
    log_path = repo_root / AUDIT_LOG
    if not log_path.is_file():
        return []
    out: list[dict] = []
    with log_path.open("r", encoding="utf-8") as fh:
        for line in fh:
            line = line.strip()
            if not line:
                continue
            try:
                out.append(json.loads(line))
            except json.JSONDecodeError:
                continue
    if last <= 0:
        return out
    return out[-last:]
