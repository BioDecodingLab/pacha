"""The lock on an unsent answer to a restricted field, which only a coordinator's computer opens.

The file of a person's unsent answers leaves PACHA through her own hands, so anyone may hold it.
An answer to a restricted field therefore goes into the file locked (rule 25 of D-993, D-360).
PACHA already knows one public key of each coordinator's computer, the Ed25519 key that signs its
records (D-581), and the lock uses that key as follows:

1. An Ed25519 public key and an X25519 public key are the same point of one curve written in two
   ways. RFC 7748, section 4.1, gives the formula between them, which libsodium and age use too.
   Only the holder of the private signing key can compute the private X25519 key.
2. HPKE, the hybrid public key encryption of RFC 9180, encrypts the answer to the X25519 key. Each
   encryption draws a fresh key, and an altered copy does not open.

An answer for coordinators with three computers holds three locked copies, one for each computer,
and any one of them opens as the whole answer. «Seal» stays the word for a record's own
fingerprint (docs/glossary.md).
"""

import base64
from collections.abc import Sequence
from dataclasses import dataclass
from typing import Annotated, Final

from cryptography.hazmat.primitives.asymmetric.x25519 import X25519PublicKey
from cryptography.hazmat.primitives.hpke import AEAD, KDF, KEM, Suite
from pydantic import Field

from pacha.shared_kernel.frozen import FrozenModel
from pacha.shared_kernel.identifiers import ComputerKeyId
from pacha.shared_kernel.records import KeyFingerprint

# The prime of the curve behind both kinds of key, 2 to the power 255 less 19 (RFC 7748).
_FIELD_PRIME: Final = 2**255 - 19
# An Ed25519 public key holds the point's y in its lower 255 bits and the sign of x in the top one.
_Y_BITS: Final = 2**255 - 1
_KEY_BYTES: Final = 32
LOCK_SUITE: Final = Suite(KEM.X25519, KDF.HKDF_SHA256, AEAD.CHACHA20_POLY1305)
"""The HPKE suite of the lock, whose three algorithms RFC 9180 names."""
LOCK_PURPOSE: Final = b"PACHA unsent answer 1"
"""What every locked copy is bound to, so that no other encrypted text of PACHA passes as an
answer."""


@dataclass(frozen=True, slots=True)
class LockingKey:
    """The public signing key of a coordinator's computer, to which answers are locked.

    Attributes:
        key: The key, by its full fingerprint.
        public_key: The 32 bytes of the Ed25519 public key.
    """

    key: ComputerKeyId
    public_key: bytes


class LockedCopy(FrozenModel):
    """One copy of an answer, which one coordinator's computer can open.

    Attributes:
        key: The signing key of that computer, by its full fingerprint.
        encrypted: The HPKE message in Base64: the sender's 32-byte key, then the encrypted line.
    """

    key: KeyFingerprint
    encrypted: Annotated[str, Field(min_length=1)]


class LockedAnswer(FrozenModel):
    """The line of the file that holds a locked answer; the line tells nothing else about it.

    Attributes:
        locked_for: One locked copy of the answer for each computer that may open it.
    """

    locked_for: Annotated[tuple[LockedCopy, ...], Field(min_length=1)]


def encryption_key_of(public_key: bytes) -> X25519PublicKey:
    """Give the X25519 form of an Ed25519 public key.

    Args:
        public_key: The 32 bytes of the Ed25519 public key.

    Returns:
        The key to which PACHA encrypts for the holder of the signing key.
    """
    y = int.from_bytes(public_key, "little") & _Y_BITS
    u = (1 + y) * pow(1 - y, -1, _FIELD_PRIME) % _FIELD_PRIME
    return X25519PublicKey.from_public_bytes(u.to_bytes(_KEY_BYTES, "little"))


def lock(line: bytes, keys: Sequence[LockingKey]) -> LockedAnswer:
    """Lock an answer so that only the computers of the given keys open it.

    Args:
        line: The answer's line as the outbox stored it, so the opened answer keeps its
            fingerprint (D-1092).
        keys: The keys of the coordinators' computers, at least one.

    Returns:
        The locked answer.

    Raises:
        ValueError: When no key is given, since nobody could then open the answer.
    """
    return LockedAnswer(
        locked_for=tuple(
            LockedCopy(
                key=key.key,
                encrypted=base64.b64encode(
                    LOCK_SUITE.encrypt(line, encryption_key_of(key.public_key), info=LOCK_PURPOSE)
                ).decode("ascii"),
            )
            for key in keys
        )
    )
