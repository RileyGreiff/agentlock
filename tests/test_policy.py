from pathlib import Path

import pytest

from agentlock.errors import PolicyLoadError, PolicyValidationError
from agentlock.policy import load_policy


def test_load_valid_policy(repo: Path):
    pol = load_policy(repo)
    assert pol.version == 1
    assert pol.default.read == "allow"
    assert any(r.path == "src/core/**" for r in pol.rules)


def test_missing_policy_file(tmp_path: Path):
    with pytest.raises(PolicyLoadError):
        load_policy(tmp_path)


def test_malformed_yaml(repo: Path):
    (repo / ".ai-policy.yaml").write_text("version: 1\ndefault: [oops\n", encoding="utf-8")
    with pytest.raises(PolicyLoadError):
        load_policy(repo)


def test_invalid_permission_value(repo: Path):
    (repo / ".ai-policy.yaml").write_text(
        "version: 1\ndefault:\n  read: maybe\n  write: deny\n  delete: deny\n  suggest: deny\nrules: []\n",
        encoding="utf-8",
    )
    with pytest.raises(PolicyValidationError):
        load_policy(repo)


def test_top_level_not_mapping(repo: Path):
    (repo / ".ai-policy.yaml").write_text("- just\n- a\n- list\n", encoding="utf-8")
    with pytest.raises(PolicyValidationError):
        load_policy(repo)
