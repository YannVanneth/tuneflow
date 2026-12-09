import pytest


def leaked_parts(secret: str, text: str, min_len: int = 4) -> list[str]:
    """Every piece of `secret` at least `min_len` long that shows up in `text`."""
    return [
        secret[i:j]
        for i in range(len(secret))
        for j in range(i + min_len, len(secret) + 1)
        if secret[i:j] in text
    ]


@pytest.fixture
def no_secret_part():
    def check(secret: str, text: str) -> None:
        assert leaked_parts(secret, text) == [], f"part of the secret leaked: {text!r}"

    return check
