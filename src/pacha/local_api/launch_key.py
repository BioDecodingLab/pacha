"""The launch key: the secret that the window hands the core at each start (S9 of D-1061).

Every request to the local API carries the key, so a web page or another program on the
same computer cannot call the core (ADR-0025).
"""

import secrets
from dataclasses import dataclass, field
from typing import Final

# 32 characters keep the key out of reach of guessing; the window makes it from random
# bytes, so a shorter key means the window or a test built it wrongly.
MINIMUM_LENGTH: Final = 32


class LaunchKeyTooShortError(ValueError):
    """The key handed to the core is shorter than MINIMUM_LENGTH characters."""


@dataclass(frozen=True, slots=True)
class LaunchKey:
    """The secret of one launch, which never appears in a printed form or a log.

    The value stays out of repr because logs never hold a key (QA-0).

    Attributes:
        value: The key's text, at least MINIMUM_LENGTH characters long.

    Raises:
        LaunchKeyTooShortError: The value is shorter than MINIMUM_LENGTH characters.
    """

    value: str = field(repr=False)

    def __post_init__(self) -> None:
        """Refuse a key that is too short to resist guessing."""
        if len(self.value) < MINIMUM_LENGTH:
            message = f"a launch key needs at least {MINIMUM_LENGTH} characters"
            raise LaunchKeyTooShortError(message)

    def matches(self, presented: str) -> bool:
        """Tell whether a request presented this key.

        The comparison takes the same time wherever the texts differ, so the time of a
        refusal reveals nothing about the key.

        Args:
            presented: The key that a request carries.

        Returns:
            True when the presented text equals the key.
        """
        return secrets.compare_digest(self.value.encode(), presented.encode())
