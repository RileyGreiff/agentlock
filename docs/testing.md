# Testing

```bash
.venv/Scripts/python -m pytest
```

44 tests, ~1s. They map directly to policy semantics so a failure points
straight at the rule that broke.

## Files

| file | what it covers |
|---|---|
| `tests/conftest.py` | shared `repo` fixture (fresh temp repo + sample policy) and `sample_repo_copy` fixture |
| `tests/test_policy.py` | policy load + validation (5) |
| `tests/test_matcher.py` | glob matching + specificity (7) |
| `tests/test_engine.py` | every decision branch for every operation (15) |
| `tests/test_diffing.py` | patch generation, new-file diff, collision handling (3) |
| `tests/test_audit.py` | append-only log + engine-driven entries (5) |
| `tests/test_cli.py` | typer CLI exit codes, JSON output, no-leak read-deny (8) |
| `tests/test_integration_sample_repo.py` | end-to-end realistic sequence on `examples/sample_repo` (1) |

## Success criteria

The MVP is held to four measurable outcomes:

**A. Policy enforcement accuracy**
- 100% of allowed operations succeed
- 100% of denied operations are blocked
- 100% of patch_only cases leave the original file untouched and produce a patch

**B. Self-protection accuracy**
- `.ai-policy.yaml` cannot be written through AgentLock (covered by `test_write_policy_file_denied_and_no_patch`)
- `.ai-policy.yaml` cannot be suggested through AgentLock (`test_suggest_policy_file_denied`)
- `.agentlock/**` is unreadable through AgentLock (`test_read_agentlock_internal_denied`)

**C. Audit completeness**
- every engine call produces exactly one audit entry
- patch_only entries record the patch path
- `check` does *not* produce an audit entry (`test_check_does_not_audit`)

**D. Determinism**
- same command on same repo state → same decision
- patch filenames may vary by UTC second; decision and structure do not

## Integration test

`test_integration_sample_repo.py` runs the full sequence below against a
copy of `examples/sample_repo`:

1. read `docs/notes.md` → allowed
2. write `docs/notes.md` → allowed (file actually updated)
3. write `src/core/auth.py` → patch_only (file unchanged, patch on disk)
4. read `secrets/prod.env` → denied (no content)
5. write `.ai-policy.yaml` → denied (no patch, since suggest is denied too)
6. delete `docs/notes.md` → denied

The audit log is then asserted to have exactly 6 entries in the expected
decision order: `[allowed, allowed, patch_only, denied, denied, denied]`.
