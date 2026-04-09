"""Loading and validation of the .ai-policy.yaml repo policy file."""

from __future__ import annotations

from pathlib import Path

import yaml
from pydantic import ValidationError

from .constants import POLICY_FILENAME
from .errors import PolicyLoadError, PolicyValidationError
from .models import PolicyFile


def load_policy(repo_root: Path) -> PolicyFile:
    """Load and validate the policy file at ``<repo_root>/.ai-policy.yaml``."""
    policy_path = Path(repo_root) / POLICY_FILENAME
    if not policy_path.is_file():
        raise PolicyLoadError(f"policy file not found: {policy_path}")

    try:
        raw_text = policy_path.read_text(encoding="utf-8")
    except OSError as exc:
        raise PolicyLoadError(f"could not read policy file {policy_path}: {exc}") from exc

    try:
        data = yaml.safe_load(raw_text)
    except yaml.YAMLError as exc:
        raise PolicyLoadError(f"malformed YAML in {policy_path}: {exc}") from exc

    if not isinstance(data, dict):
        raise PolicyValidationError(
            f"policy file {policy_path} must contain a mapping at the top level"
        )

    try:
        return PolicyFile.model_validate(data)
    except ValidationError as exc:
        raise PolicyValidationError(f"invalid policy schema in {policy_path}: {exc}") from exc
