from agentlock.matcher import _pattern_matches, match_rule
from agentlock.models import DefaultPolicy, PolicyFile, Rule


def _policy(*patterns: str) -> PolicyFile:
    return PolicyFile(
        version=1,
        default=DefaultPolicy(read="deny", write="deny", delete="deny", suggest="deny"),
        rules=[Rule(path=p, read="allow", write="allow", delete="allow", suggest="allow") for p in patterns],
    )


def test_doublestar_matches_nested():
    assert _pattern_matches("src/core/**", "src/core/auth.py")
    assert _pattern_matches("src/core/**", "src/core/sub/auth.py")
    assert not _pattern_matches("src/core/**", "src/other/auth.py")


def test_doublestar_zero_segments():
    assert _pattern_matches("src/**", "src/auth.py")
    assert _pattern_matches("src/**", "src/core/auth.py")


def test_single_star_segment_bounded():
    assert _pattern_matches("docs/*.md", "docs/notes.md")
    assert not _pattern_matches("docs/*.md", "docs/sub/notes.md")


def test_exact_match():
    assert _pattern_matches(".ai-policy.yaml", ".ai-policy.yaml")


def test_specificity_prefers_more_specific():
    pol = _policy("src/**", "src/core/**")
    rule = match_rule(pol, "src/core/auth.py")
    assert rule is not None
    assert rule.path == "src/core/**"


def test_no_match_returns_none():
    pol = _policy("docs/**")
    assert match_rule(pol, "src/main.py") is None


def test_exact_beats_glob():
    pol = _policy("src/**", "src/core/auth.py")
    rule = match_rule(pol, "src/core/auth.py")
    assert rule.path == "src/core/auth.py"
