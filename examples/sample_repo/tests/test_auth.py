from src.core.auth import login


def test_login_truthy():
    assert login("a", "b") is True


def test_login_empty():
    assert login("", "") is False
