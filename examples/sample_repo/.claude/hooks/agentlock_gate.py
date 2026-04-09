#!/usr/bin/env python
"""AgentLock <-> Claude Code PreToolUse gate.

Reads the Claude Code hook payload from stdin, decides via AgentLock,
and either allows the tool call (exit 0) or blocks it (exit 2 with a
message on stderr that gets fed back to the model).

Decision map:
  allowed     -> exit 0   (tool call proceeds)
  denied      -> exit 2   (tool call blocked, model sees the reason)
  patch_only  -> exit 2   (tool call blocked; model is told to use
                           `agentlock suggest` instead)

Only file-touching tools are gated:
  Read, Edit, Write, MultiEdit, NotebookEdit

Anything else (Bash, Grep, Glob, ...) is allowed without checking.
Bash is intentionally NOT gated in v1 -- see KNOWN HOLES in CLAUDE.md.

Fail-open: if AgentLock cannot be located or the policy file is missing,
the gate exits 0 with a warning on stderr instead of bricking the
session. Treat that as a dev convenience, not a security guarantee.
"""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

# Tools we gate, mapped to AgentLock operations.
WRITE_TOOLS = {"Edit", "Write", "MultiEdit", "NotebookEdit"}
READ_TOOLS = {"Read"}
GATED_TOOLS = WRITE_TOOLS | READ_TOOLS


def _warn(msg: str) -> None:
    sys.stderr.write(f"[agentlock-gate] {msg}\n")


def _block(msg: str) -> "int":
    """Print a message the model will see and return exit code 2."""
    sys.stderr.write(msg.rstrip() + "\n")
    return 2


def find_agentlock_bin(repo_root: Path) -> list[str] | None:
    """Locate the agentlock CLI as an argv prefix.

    Resolution order:
      1. $AGENTLOCK_BIN env var (single path)
      2. `agentlock` on PATH
      3. ../../.venv/Scripts/agentlock.exe relative to this repo
         (matches the AgentLock dev layout used in this project)
      4. ../../.venv/bin/agentlock (POSIX equivalent)
    """
    env_bin = os.environ.get("AGENTLOCK_BIN")
    if env_bin:
        return [env_bin]

    on_path = shutil.which("agentlock")
    if on_path:
        return [on_path]

    # Dev fallback: this repo lives at <agentlock-project>/examples/sample_repo
    # so the venv is two levels up.
    candidates = [
        repo_root.parent.parent / ".venv" / "Scripts" / "agentlock.exe",
        repo_root.parent.parent / ".venv" / "bin" / "agentlock",
    ]
    for c in candidates:
        if c.is_file():
            return [str(c)]
    return None


def extract_paths(tool_name: str, tool_input: dict) -> list[str]:
    """Pull out every file path the tool wants to touch."""
    if tool_name == "NotebookEdit":
        p = tool_input.get("notebook_path") or tool_input.get("file_path")
        return [p] if p else []
    p = tool_input.get("file_path")
    return [p] if p else []


def op_for_tool(tool_name: str) -> str:
    return "read" if tool_name in READ_TOOLS else "write"


def run_check(agentlock_argv: list[str], path: str, op: str, repo_root: Path) -> dict | None:
    """Call `agentlock check ... --json` and parse the result."""
    cmd = [
        *agentlock_argv,
        "check",
        path,
        "--op",
        op,
        "--repo-root",
        str(repo_root),
        "--json",
    ]
    try:
        proc = subprocess.run(
            cmd,
            stdin=subprocess.DEVNULL,
            capture_output=True,
            text=True,
            timeout=10,
        )
    except (OSError, subprocess.TimeoutExpired) as exc:
        _warn(f"agentlock invocation failed: {exc}")
        return None

    # Exit 4 = AgentLock error (bad policy / traversal). Surface stderr.
    if proc.returncode == 4:
        _warn(f"agentlock error: {proc.stderr.strip() or proc.stdout.strip()}")
        return None

    try:
        return json.loads(proc.stdout)
    except json.JSONDecodeError:
        _warn(f"could not parse agentlock JSON output: {proc.stdout!r}")
        return None


def explain(decision: dict, op: str) -> str:
    path = decision.get("normalized_path", decision.get("path", "?"))
    rule = decision.get("matched_rule") or "<default>"
    reason = decision.get("reason", "")
    d = decision.get("decision", "?")

    if d == "denied":
        return (
            f"BLOCKED by AgentLock policy.\n"
            f"  path:    {path}\n"
            f"  op:      {op}\n"
            f"  rule:    {rule}\n"
            f"  reason:  {reason}\n"
            f"Do not retry this file. Either pick a different file or "
            f"ask the user to update .ai-policy.yaml."
        )
    if d == "patch_only":
        return (
            f"BLOCKED: this file is protected. Direct write is not allowed, "
            f"but you may PROPOSE a change as a patch.\n"
            f"  path:    {path}\n"
            f"  rule:    {rule}\n"
            f"  reason:  {reason}\n"
            f"To propose a change, do this instead:\n"
            f"  1. Write your full proposed file contents to a temp file, e.g. /tmp/proposed.txt\n"
            f"  2. Run: agentlock suggest {path} --from-file /tmp/proposed.txt --repo-root .\n"
            f"  3. Tell the user the patch is in .agentlock/patches/ for review.\n"
            f"Do NOT use Edit/Write/MultiEdit on this file."
        )
    return f"unexpected decision={d!r}"


def main() -> int:
    raw = sys.stdin.read()
    if not raw.strip():
        return 0  # nothing to gate

    try:
        payload = json.loads(raw)
    except json.JSONDecodeError as exc:
        _warn(f"could not parse hook payload: {exc}")
        return 0  # fail open

    tool_name = payload.get("tool_name", "")
    tool_input = payload.get("tool_input") or {}
    if tool_name not in GATED_TOOLS:
        return 0  # not our concern

    paths = extract_paths(tool_name, tool_input)
    if not paths:
        return 0

    # cwd reported by Claude Code is the project root.
    repo_root = Path(payload.get("cwd") or os.getcwd()).resolve()

    agentlock_argv = find_agentlock_bin(repo_root)
    if agentlock_argv is None:
        _warn("agentlock CLI not found; allowing tool call (set AGENTLOCK_BIN to enforce).")
        return 0  # fail open

    op = op_for_tool(tool_name)
    for raw_path in paths:
        decision = run_check(agentlock_argv, raw_path, op, repo_root)
        if decision is None:
            # AgentLock failure -- fail open with a warning rather than
            # bricking the editor.
            _warn(f"could not get a decision for {raw_path}; allowing.")
            continue
        d = decision.get("decision")
        if d == "allowed":
            continue
        if d in ("denied", "patch_only"):
            return _block(explain(decision, op))
        _warn(f"unexpected decision payload: {decision}")
        # fail open on the unknown
    return 0


if __name__ == "__main__":
    sys.exit(main())
