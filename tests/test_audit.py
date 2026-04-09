import json
from pathlib import Path

from agentlock.audit import log_event, read_last_events
from agentlock.engine import read_file, write_file
from agentlock.models import AuditEvent
from agentlock.utils import utc_timestamp


def _ev(**over):
    base = dict(
        timestamp=utc_timestamp(),
        operation="read",
        path="docs/notes.md",
        repo_root="/tmp",
        decision="allowed",
        matched_rule="docs/**",
        reason="ok",
        patch_file=None,
        success=True,
        error=None,
    )
    base.update(over)
    return AuditEvent(**base)


def test_log_and_read_back(repo: Path):
    log_event(repo, _ev())
    log_event(repo, _ev(operation="write", decision="denied", success=False))
    rows = read_last_events(repo, last=10)
    assert len(rows) == 2
    assert rows[0]["operation"] == "read"
    assert rows[1]["decision"] == "denied"


def test_engine_writes_audit_for_allowed(repo: Path):
    read_file(repo, "docs/notes.md")
    rows = read_last_events(repo, last=10)
    assert len(rows) == 1
    assert rows[0]["operation"] == "read"
    assert rows[0]["decision"] == "allowed"


def test_engine_writes_audit_for_denied(repo: Path):
    read_file(repo, "secrets/prod.env")
    rows = read_last_events(repo, last=10)
    assert len(rows) == 1
    assert rows[0]["decision"] == "denied"


def test_audit_records_patch_path_for_patch_only(repo: Path):
    write_file(repo, "src/core/auth.py", "def login(): return False\n")
    rows = read_last_events(repo, last=10)
    assert len(rows) == 1
    assert rows[0]["decision"] == "patch_only"
    assert rows[0]["patch_file"] is not None


def test_audit_jsonl_is_valid(repo: Path):
    log_event(repo, _ev())
    log_path = repo / ".agentlock" / "audit.jsonl"
    for line in log_path.read_text(encoding="utf-8").splitlines():
        json.loads(line)
