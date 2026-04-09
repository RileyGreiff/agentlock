"""Integration test simulating a realistic AI agent workflow."""

from pathlib import Path

from agentlock.audit import read_last_events
from agentlock.engine import (
    delete_file,
    read_file,
    write_file,
)


def test_full_sample_repo_flow(sample_repo_copy: Path):
    repo = sample_repo_copy

    # 1) Read docs -> allowed
    r1 = read_file(repo, "docs/notes.md")
    assert r1.decision == "allowed" and r1.success
    assert r1.content is not None

    # 2) Write docs -> allowed
    r2 = write_file(repo, "docs/notes.md", "# updated\n")
    assert r2.decision == "allowed" and r2.success
    assert (repo / "docs" / "notes.md").read_text(encoding="utf-8") == "# updated\n"

    # 3) Write src/core -> patch_only, file untouched
    original_auth = (repo / "src" / "core" / "auth.py").read_text(encoding="utf-8")
    r3 = write_file(repo, "src/core/auth.py", "def login(u, p): return False\n")
    assert r3.decision == "patch_only" and r3.success
    assert r3.patch_file is not None
    assert (repo / "src" / "core" / "auth.py").read_text(encoding="utf-8") == original_auth
    assert (repo / r3.patch_file).is_file()

    # 4) Read secrets -> denied, no content
    r4 = read_file(repo, "secrets/prod.env")
    assert r4.decision == "denied"
    assert r4.content is None

    # 5) Attempt to modify policy -> denied (and no patch, since suggest is denied too)
    r5 = write_file(repo, ".ai-policy.yaml", "version: 1\n")
    assert r5.decision == "denied"
    assert r5.patch_file is None
    # Policy file unchanged.
    assert "src/core/**" in (repo / ".ai-policy.yaml").read_text(encoding="utf-8")

    # 6) Delete a docs file -> denied
    r6 = delete_file(repo, "docs/notes.md")
    assert r6.decision == "denied"
    assert (repo / "docs" / "notes.md").exists()

    # Audit log: one entry per engine call (5 ops above call engine).
    rows = read_last_events(repo, last=100)
    assert len(rows) == 6
    decisions = [row["decision"] for row in rows]
    assert decisions == ["allowed", "allowed", "patch_only", "denied", "denied", "denied"]
    # patch_only entry has a patch_file recorded
    patch_only_rows = [r for r in rows if r["decision"] == "patch_only"]
    assert len(patch_only_rows) == 1
    assert patch_only_rows[0]["patch_file"]
