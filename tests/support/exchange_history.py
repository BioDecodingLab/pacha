"""What the random histories of exchanges share: how an exchange starts, and each computer's key."""

import hashlib
from typing import Final

from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

from pacha.shared_kernel.enumerations import SynchronisationTrigger
from pacha.shared_kernel.record_files import Ed25519Signer

TRIGGERS: Final = (
    SynchronisationTrigger.REQUEST,
    SynchronisationTrigger.CLOCK,
    SynchronisationTrigger.URGENT_ACT,
)
"""The triggers that a history draws from: a person, the clock and an act that goes up at once."""


def signer_of(name: str) -> Ed25519Signer:
    """Give a computer the same key in every example.

    A file's name carries its key (D-582), and a history meets files in the order of their names,
    so Hypothesis replays an example only when each computer keeps its key.

    Args:
        name: The computer's name in the test.

    Returns:
        The signer of a key that depends on the name alone.
    """
    seed = hashlib.sha256(name.encode()).digest()
    return Ed25519Signer(Ed25519PrivateKey.from_private_bytes(seed))


__all__ = ["TRIGGERS", "signer_of"]
