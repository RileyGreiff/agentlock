"""Payment core. Protected: AI may suggest patches but not write directly."""


def charge(account: str, amount: float) -> bool:
    return amount > 0
