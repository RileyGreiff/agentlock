from pathlib import Path

from agentlock.diffing import generate_patch


def test_generate_patch_for_existing_file(repo: Path):
    p = generate_patch(repo, "docs/notes.md", "old\n", "new\n")
    assert p.exists()
    assert p.parent == repo / ".agentlock" / "patches"
    text = p.read_text(encoding="utf-8")
    assert "-old" in text and "+new" in text
    assert "a/docs/notes.md" in text
    assert "b/docs/notes.md" in text


def test_generate_patch_for_new_file(repo: Path):
    p = generate_patch(repo, "src/core/brand_new.py", "", "x = 1\n")
    text = p.read_text(encoding="utf-8")
    assert "/dev/null" in text
    assert "+x = 1" in text


def test_patch_filename_collision_does_not_overwrite(repo: Path):
    p1 = generate_patch(repo, "docs/a.md", "", "1\n")
    p2 = generate_patch(repo, "docs/a.md", "", "2\n")
    assert p1 != p2
    assert p1.exists() and p2.exists()
