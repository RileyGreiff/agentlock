import json
from pathlib import Path

from typer.testing import CliRunner

from agentlock.cli import app

runner = CliRunner()


def _run(*args):
    return runner.invoke(app, list(args))


def test_check_command_json(repo: Path):
    res = _run("check", "src/core/auth.py", "--op", "write", "--repo-root", str(repo), "--json")
    assert res.exit_code == 0
    data = json.loads(res.stdout)
    assert data["decision"] == "patch_only"
    assert data["matched_rule"] == "src/core/**"


def test_check_denied_exit_code(repo: Path):
    res = _run("check", "secrets/prod.env", "--op", "read", "--repo-root", str(repo), "--json")
    assert res.exit_code == 2
    data = json.loads(res.stdout)
    assert data["decision"] == "denied"


def test_write_allowed_modifies_file(repo: Path, tmp_path: Path):
    src = tmp_path / "input.md"
    src.write_text("# hello\n", encoding="utf-8")
    res = _run("write", "docs/new.md", "--from-file", str(src), "--repo-root", str(repo), "--json")
    assert res.exit_code == 0
    data = json.loads(res.stdout)
    assert data["decision"] == "allowed"
    assert (repo / "docs" / "new.md").read_text(encoding="utf-8") == "# hello\n"


def test_write_patch_only_does_not_modify(repo: Path, tmp_path: Path):
    original = (repo / "src" / "core" / "auth.py").read_text(encoding="utf-8")
    src = tmp_path / "input.py"
    src.write_text("def login(): return False\n", encoding="utf-8")
    res = _run("write", "src/core/auth.py", "--from-file", str(src), "--repo-root", str(repo), "--json")
    assert res.exit_code == 0  # patch_only is success
    data = json.loads(res.stdout)
    assert data["decision"] == "patch_only"
    assert data["patch_file"] is not None
    assert (repo / "src" / "core" / "auth.py").read_text(encoding="utf-8") == original


def test_read_denied_no_stdout_content(repo: Path):
    res = _run("read", "secrets/prod.env", "--repo-root", str(repo))
    assert res.exit_code == 2
    # No file content should leak; only the human status line.
    assert "DENIED" in res.stdout


def test_read_denied_json_no_content_field_value(repo: Path):
    res = _run("read", "secrets/prod.env", "--repo-root", str(repo), "--json")
    assert res.exit_code == 2
    data = json.loads(res.stdout)
    assert data["decision"] == "denied"
    assert data.get("content") is None


def test_read_allowed_prints_content(repo: Path):
    res = _run("read", "docs/notes.md", "--repo-root", str(repo))
    assert res.exit_code == 0
    assert "Notes" in res.stdout


def test_audit_command_lists_events(repo: Path):
    _run("read", "docs/notes.md", "--repo-root", str(repo))
    _run("read", "secrets/prod.env", "--repo-root", str(repo))
    res = _run("audit", "--repo-root", str(repo), "--json")
    assert res.exit_code == 0
    data = json.loads(res.stdout)
    assert len(data) == 2
    assert {d["decision"] for d in data} == {"allowed", "denied"}
