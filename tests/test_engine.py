from pathlib import Path

import pytest

from agentlock.engine import (
    check_operation,
    delete_file,
    read_file,
    suggest_patch,
    write_file,
)
from agentlock.errors import PathResolutionError


def test_read_docs_allowed(repo: Path):
    r = read_file(repo, "docs/notes.md")
    assert r.decision == "allowed" and r.success
    assert "Notes" in r.content


def test_read_secrets_denied(repo: Path):
    r = read_file(repo, "secrets/prod.env")
    assert r.decision == "denied"
    assert r.content is None
    assert not r.success


def test_write_docs_allowed_modifies_file(repo: Path):
    r = write_file(repo, "docs/new.md", "# new\n")
    assert r.decision == "allowed" and r.success
    assert (repo / "docs" / "new.md").read_text(encoding="utf-8") == "# new\n"


def test_write_src_core_becomes_patch_only(repo: Path):
    original = (repo / "src" / "core" / "auth.py").read_text(encoding="utf-8")
    r = write_file(repo, "src/core/auth.py", "def login(): return False\n")
    assert r.decision == "patch_only"
    assert r.success
    assert r.patch_file is not None
    # Original file untouched.
    assert (repo / "src" / "core" / "auth.py").read_text(encoding="utf-8") == original
    # Patch file exists and contains a diff hunk.
    patch_text = (repo / r.patch_file).read_text(encoding="utf-8")
    assert patch_text.startswith("---")
    assert "+def login(): return False" in patch_text


def test_write_secrets_denied(repo: Path):
    r = write_file(repo, "secrets/prod.env", "stuff")
    assert r.decision == "denied"
    assert not r.success
    assert (repo / "secrets" / "prod.env").read_text(encoding="utf-8") == ""


def test_write_policy_file_denied_and_no_patch(repo: Path):
    r = write_file(repo, ".ai-policy.yaml", "version: 1\n")
    assert r.decision == "denied"
    assert r.patch_file is None


def test_suggest_policy_file_denied(repo: Path):
    r = suggest_patch(repo, ".ai-policy.yaml", "version: 1\n")
    assert r.decision == "denied"


def test_read_agentlock_internal_denied(repo: Path):
    (repo / ".agentlock").mkdir(exist_ok=True)
    (repo / ".agentlock" / "secret.txt").write_text("hi", encoding="utf-8")
    r = read_file(repo, ".agentlock/secret.txt")
    assert r.decision == "denied"
    assert r.content is None


def test_delete_tests_allowed(repo: Path):
    target = repo / "tests" / "test_auth.py"
    assert target.exists()
    r = delete_file(repo, "tests/test_auth.py")
    assert r.decision == "allowed" and r.success
    assert not target.exists()


def test_delete_docs_denied(repo: Path):
    r = delete_file(repo, "docs/notes.md")
    assert r.decision == "denied"
    assert (repo / "docs" / "notes.md").exists()


def test_suggest_creates_patch_for_new_file(repo: Path):
    r = suggest_patch(repo, "src/core/brand_new.py", "x = 1\n")
    assert r.decision == "patch_only" and r.success
    assert r.patch_file is not None
    patch_text = (repo / r.patch_file).read_text(encoding="utf-8")
    assert "+x = 1" in patch_text


def test_check_does_not_audit(repo: Path):
    check_operation(repo, "docs/notes.md", "write")
    audit_log = repo / ".agentlock" / "audit.jsonl"
    assert not audit_log.exists()


def test_check_write_src_core_reports_patch_only(repo: Path):
    r = check_operation(repo, "src/core/auth.py", "write")
    assert r.decision == "patch_only"
    # And no file was modified, no patch generated.
    assert r.patch_file is None


def test_path_traversal_rejected(repo: Path):
    with pytest.raises(PathResolutionError):
        read_file(repo, "../escape.txt")


def test_unmatched_path_uses_default(repo: Path):
    # default: read=allow, write=deny, suggest=allow
    (repo / "misc.txt").write_text("hello", encoding="utf-8")
    r = read_file(repo, "misc.txt")
    assert r.decision == "allowed"
    r2 = write_file(repo, "misc.txt", "world")
    assert r2.decision == "patch_only"  # default write=deny + suggest=allow
