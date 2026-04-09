"""Shared pytest fixtures for AgentLock tests."""

from __future__ import annotations

import shutil
from pathlib import Path

import pytest

SAMPLE_POLICY = """\
version: 1

default:
  read: allow
  write: deny
  delete: deny
  suggest: allow

rules:
  - path: ".ai-policy.yaml"
    read: allow
    write: deny
    delete: deny
    suggest: deny

  - path: ".agentlock/**"
    read: deny
    write: deny
    delete: deny
    suggest: deny

  - path: "src/core/**"
    read: allow
    write: deny
    delete: deny
    suggest: allow

  - path: "docs/**"
    read: allow
    write: allow
    delete: deny
    suggest: allow

  - path: "tests/**"
    read: allow
    write: allow
    delete: allow
    suggest: allow

  - path: "secrets/**"
    read: deny
    write: deny
    delete: deny
    suggest: deny
"""


def _populate_repo(root: Path) -> None:
    (root / ".ai-policy.yaml").write_text(SAMPLE_POLICY, encoding="utf-8")
    (root / "docs").mkdir()
    (root / "docs" / "notes.md").write_text("# Notes\n", encoding="utf-8")
    (root / "src" / "core").mkdir(parents=True)
    (root / "src" / "core" / "auth.py").write_text("def login(): return True\n", encoding="utf-8")
    (root / "src" / "core" / "payment.py").write_text("def charge(): return True\n", encoding="utf-8")
    (root / "tests").mkdir()
    (root / "tests" / "test_auth.py").write_text("def test_x(): assert True\n", encoding="utf-8")
    (root / "secrets").mkdir()
    (root / "secrets" / "prod.env").write_text("", encoding="utf-8")


@pytest.fixture
def repo(tmp_path: Path) -> Path:
    """A fresh temp repo populated with a sample policy and files."""
    root = tmp_path / "repo"
    root.mkdir()
    _populate_repo(root)
    return root


@pytest.fixture
def sample_repo_copy(tmp_path: Path) -> Path:
    """A copy of examples/sample_repo for the integration test."""
    src = Path(__file__).resolve().parents[1] / "examples" / "sample_repo"
    dst = tmp_path / "sample_repo"
    shutil.copytree(src, dst)
    # Strip any leftover .agentlock state from previous CLI demos so the
    # integration test starts from a clean slate.
    stale = dst / ".agentlock"
    if stale.exists():
        shutil.rmtree(stale)
    return dst
