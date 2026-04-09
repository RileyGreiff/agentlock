"""Synthetic Claude Code hook payloads, fired at agentlock_gate.py.

Run: python .claude/hooks/_test_payloads.py
"""

from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
GATE = REPO / ".claude" / "hooks" / "agentlock_gate.py"

CASES = [
    ("Edit docs/notes.md",            "Edit",  "docs/notes.md",                   0),
    ("Edit src/core/auth.py",         "Edit",  "src/core/auth.py",                2),
    ("Write src/core/auth.py",        "Write", "src/core/auth.py",                2),
    ("Read secrets/prod.env",         "Read",  "secrets/prod.env",                2),
    ("Write secrets/prod.env",        "Write", "secrets/prod.env",                2),
    ("Write .ai-policy.yaml",         "Write", ".ai-policy.yaml",                 2),
    ("Edit .claude/hooks/agentlock_gate.py", "Edit", ".claude/hooks/agentlock_gate.py", 2),
    ("Read docs/notes.md",            "Read",  "docs/notes.md",                   0),
    ("Bash (untouched)",              "Bash",  None,                              0),
]


def run_case(label: str, tool: str, path: str | None, expected: int) -> bool:
    payload = {
        "hook_event_name": "PreToolUse",
        "tool_name": tool,
        "tool_input": {"command": "ls"} if tool == "Bash" else {"file_path": path},
        "cwd": str(REPO),
    }
    proc = subprocess.run(
        [sys.executable, str(GATE)],
        input=json.dumps(payload),
        capture_output=True,
        text=True,
    )
    ok = proc.returncode == expected
    mark = "PASS" if ok else "FAIL"
    print(f"[{mark}] {label}: exit={proc.returncode} (expected {expected})")
    if not ok or proc.stderr.strip():
        for line in proc.stderr.splitlines():
            print(f"       stderr: {line}")
    return ok


def main() -> int:
    results = [run_case(*c) for c in CASES]
    total = len(results)
    passed = sum(results)
    print(f"\n{passed}/{total} cases passed")
    return 0 if passed == total else 1


if __name__ == "__main__":
    sys.exit(main())
