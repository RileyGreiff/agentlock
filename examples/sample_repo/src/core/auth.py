"""Authentication core. Protected: AI may suggest patches but not write directly."""


def login(user: str, password: str) -> bool:
    return bool(user) and bool(password)
