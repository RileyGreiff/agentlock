"""Typer CLI for AgentLock."""

from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Optional

import typer

from . import __version__
from .audit import read_last_events
from .constants import (
    DECISION_ALLOWED,
    DECISION_DENIED,
    DECISION_PATCH_ONLY,
)
from .engine import (
    check_operation,
    delete_file,
    read_file,
    suggest_patch,
    write_file,
)
from .errors import AgentLockError
from .models import DecisionResult
from .utils import find_repo_root

app = typer.Typer(
    add_completion=False,
    help="Local-first policy-enforced file access for AI agents.",
    no_args_is_help=True,
)

RepoRootOpt = typer.Option(
    None,
    "--repo-root",
    help="Repo root containing .ai-policy.yaml. Defaults to nearest ancestor.",
)
JsonOpt = typer.Option(False, "--json", help="Emit structured JSON instead of human text.")


def _resolve_root(repo_root: Optional[Path]) -> Path:
    return find_repo_root(repo_root)


def _result_to_dict(result: DecisionResult, *, include_content: bool) -> dict:
    data = result.model_dump()
    if not include_content:
        data.pop("content", None)
    return data


def _exit_code_for(result: DecisionResult) -> int:
    if result.decision == DECISION_DENIED:
        return 2
    if not result.success:
        return 3
    # allowed and patch_only both exit 0
    return 0


def _emit(result: DecisionResult, json_mode: bool, *, include_content: bool = False) -> None:
    if json_mode:
        typer.echo(json.dumps(_result_to_dict(result, include_content=include_content)))
        return
    line = (
        f"[{result.decision.upper()}] {result.operation} {result.normalized_path}"
        f"  rule={result.matched_rule or '<default>'}"
    )
    typer.echo(line)
    if result.reason:
        typer.echo(f"  reason: {result.reason}")
    if result.patch_file:
        typer.echo(f"  patch:  {result.patch_file}")
    if result.error:
        typer.echo(f"  error:  {result.error}", err=True)


def _handle_agentlock_error(exc: AgentLockError, json_mode: bool) -> "typer.Exit":
    msg = f"{type(exc).__name__}: {exc}"
    if json_mode:
        typer.echo(json.dumps({"success": False, "error": msg}))
    else:
        typer.echo(msg, err=True)
    return typer.Exit(code=4)


@app.command("check")
def cmd_check(
    path: str = typer.Argument(..., help="Repo-relative target path."),
    op: str = typer.Option(..., "--op", help="Operation: read|write|delete|suggest"),
    repo_root: Optional[Path] = RepoRootOpt,
    json_out: bool = JsonOpt,
) -> None:
    """Show what AgentLock would decide for an operation, without performing it."""
    try:
        root = _resolve_root(repo_root)
        result = check_operation(root, path, op)
    except AgentLockError as exc:
        raise _handle_agentlock_error(exc, json_out)
    _emit(result, json_out)
    raise typer.Exit(code=_exit_code_for(result))


@app.command("read")
def cmd_read(
    path: str = typer.Argument(...),
    repo_root: Optional[Path] = RepoRootOpt,
    json_out: bool = JsonOpt,
) -> None:
    """Read a file through the policy gateway."""
    try:
        root = _resolve_root(repo_root)
        result = read_file(root, path)
    except AgentLockError as exc:
        raise _handle_agentlock_error(exc, json_out)

    if json_out:
        # In JSON mode, include content only when allowed and successful.
        include = result.decision == DECISION_ALLOWED and result.success
        typer.echo(json.dumps(_result_to_dict(result, include_content=include)))
    else:
        if result.decision == DECISION_ALLOWED and result.success and result.content is not None:
            sys.stdout.write(result.content)
            if not result.content.endswith("\n"):
                sys.stdout.write("\n")
        else:
            _emit(result, json_mode=False)
    raise typer.Exit(code=_exit_code_for(result))


def _read_input_file(p: Path) -> str:
    try:
        return p.read_text(encoding="utf-8")
    except OSError as exc:
        typer.echo(f"could not read --from-file {p}: {exc}", err=True)
        raise typer.Exit(code=5)


@app.command("write")
def cmd_write(
    path: str = typer.Argument(...),
    from_file: Path = typer.Option(..., "--from-file", help="File holding the new content."),
    repo_root: Optional[Path] = RepoRootOpt,
    json_out: bool = JsonOpt,
) -> None:
    """Write a file through the policy gateway. Falls back to a patch if write is denied but suggest is allowed."""
    new_content = _read_input_file(from_file)
    try:
        root = _resolve_root(repo_root)
        result = write_file(root, path, new_content)
    except AgentLockError as exc:
        raise _handle_agentlock_error(exc, json_out)
    _emit(result, json_out)
    raise typer.Exit(code=_exit_code_for(result))


@app.command("suggest")
def cmd_suggest(
    path: str = typer.Argument(...),
    from_file: Path = typer.Option(..., "--from-file"),
    repo_root: Optional[Path] = RepoRootOpt,
    json_out: bool = JsonOpt,
) -> None:
    """Generate a patch for a proposed change without modifying the file."""
    new_content = _read_input_file(from_file)
    try:
        root = _resolve_root(repo_root)
        result = suggest_patch(root, path, new_content)
    except AgentLockError as exc:
        raise _handle_agentlock_error(exc, json_out)
    _emit(result, json_out)
    raise typer.Exit(code=_exit_code_for(result))


@app.command("delete")
def cmd_delete(
    path: str = typer.Argument(...),
    repo_root: Optional[Path] = RepoRootOpt,
    json_out: bool = JsonOpt,
) -> None:
    """Delete a file through the policy gateway."""
    try:
        root = _resolve_root(repo_root)
        result = delete_file(root, path)
    except AgentLockError as exc:
        raise _handle_agentlock_error(exc, json_out)
    _emit(result, json_out)
    raise typer.Exit(code=_exit_code_for(result))


@app.command("audit")
def cmd_audit(
    repo_root: Optional[Path] = RepoRootOpt,
    last: int = typer.Option(20, "--last", help="Number of recent events to show."),
    json_out: bool = JsonOpt,
) -> None:
    """Show recent audit log entries."""
    try:
        root = _resolve_root(repo_root)
        events = read_last_events(root, last)
    except AgentLockError as exc:
        raise _handle_agentlock_error(exc, json_out)

    if json_out:
        typer.echo(json.dumps(events))
        raise typer.Exit(code=0)

    if not events:
        typer.echo("(no audit entries)")
        raise typer.Exit(code=0)
    for ev in events:
        line = (
            f"{ev.get('timestamp', '?')}  "
            f"{ev.get('operation', '?'):7s}  "
            f"{ev.get('decision', '?'):10s}  "
            f"{ev.get('path', '?')}"
        )
        if ev.get("patch_file"):
            line += f"  patch={ev['patch_file']}"
        typer.echo(line)
    raise typer.Exit(code=0)


@app.command("version")
def cmd_version() -> None:
    """Print the AgentLock version."""
    typer.echo(__version__)


if __name__ == "__main__":
    app()
