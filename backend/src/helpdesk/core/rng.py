"""Injectable randomness for OTP codes, temporary passwords and tokens."""

import random
import secrets
from collections.abc import Sequence
from typing import Protocol


class Rng(Protocol):
    def digits(self, length: int) -> str: ...

    def token(self, length: int, alphabet: str) -> str: ...


class SystemRng:
    """Cryptographically secure; the only implementation allowed outside evaluation."""

    def digits(self, length: int) -> str:
        return self.token(length, "0123456789")

    def token(self, length: int, alphabet: Sequence[str]) -> str:
        return "".join(secrets.choice(alphabet) for _ in range(length))


class SeededRng:
    """Reproducible values for tests and evaluation runs (NFR-REL-03). Never for real use."""

    def __init__(self, seed: int | str) -> None:
        self._random = random.Random(seed)  # noqa: S311 - reproducibility is the point

    def digits(self, length: int) -> str:
        return self.token(length, "0123456789")

    def token(self, length: int, alphabet: Sequence[str]) -> str:
        return "".join(self._random.choice(alphabet) for _ in range(length))
