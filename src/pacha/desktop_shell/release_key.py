"""PACHA's release key: the public half that checks a version's signature before PACHA installs it.

The release workflow signs each version record with the private half of one Ed25519 key, which
only GitHub's encrypted secrets hold (C26 of D-1066, C50 of D-1075). The core and the installers
carry the public half alone, so a computer can check a signature and never make one. A version
record that another key signed, that somebody altered or that carries no signature fails the
check, and PACHA neither offers nor installs it (D-592).
"""

import base64
import binascii
import logging
import os
from collections.abc import Mapping
from typing import Final, Self

from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey
from cryptography.hazmat.primitives.serialization import load_der_public_key

from pacha.desktop_shell.errors import UnreadableReleaseKeyError
from pacha.desktop_shell.ports import ReleaseKeyPort

_LOG: Final = logging.getLogger(__name__)

# The base64 text of the public half's DER form, which `openssl pkey -pubout -outform DER` writes
# for the key that the release workflow signs with (docs/contributing.md, «The release key signs
# each installer's version record at a release tag»). A person with admin rights sets it once, in
# the pull request that follows the storing of the private half in GitHub's secrets. The constant
# stays empty until then, and a core with no public half refuses every signature, so no version
# installs without a key that checks it (C50 of D-1075).
PUBLIC_HALF: Final = ""

PUBLIC_HALF_VARIABLE: Final = "PACHA_RELEASE_PUBLIC_HALF"
"""The environment variable in which the window hands the core the public half that it carries.

The installer carries the public half beside the window, as a file of its resources, and the
window hands it on at each launch, as it hands the core its version (S9 of D-1061). The build of
an installer therefore chooses its public half without a second build of the core. A window sets
the variable at every launch, empty when its installer carries no half, so a value that the
person's own shell holds never reaches an installed core (C50 of D-1075).
"""


class ReleaseKey:
    """The public half of PACHA's release key, which checks signatures and never makes one.

    The check follows ``ReleaseKeyPort``, so the shell and the folder of releases take any key
    that answers it, and a test plugs in a key of its own (C12 of D-1066).
    """

    def __init__(self, public: Ed25519PublicKey) -> None:
        """Keep the public half of a key.

        Args:
            public: The key's public half.
        """
        self._public = public

    @classmethod
    def from_text(cls, text: str) -> Self:
        """Read the public half from the base64 text of its DER form.

        Args:
            text: The text that ``PUBLIC_HALF`` holds. Line breaks and spaces around the lines
                are ignored, so a person may wrap a long line.

        Returns:
            The key.

        Raises:
            UnreadableReleaseKeyError: When the text is no base64, no public key, or the public
                half of a key of another kind than Ed25519.
        """
        try:
            der = base64.b64decode("".join(text.split()), validate=True)
            public = load_der_public_key(der)
        except (binascii.Error, ValueError) as unreadable:
            message = "the public half of the release key is no key in DER form"
            raise UnreadableReleaseKeyError(message) from unreadable
        if not isinstance(public, Ed25519PublicKey):
            message = "the public half of the release key is not an Ed25519 key"
            raise UnreadableReleaseKeyError(message)
        return cls(public)

    def signature_holds(self, text: bytes, signature: bytes) -> bool:
        """Check a signature against the release key.

        Args:
            text: What the key signed.
            signature: The signature to check. An empty or malformed signature fails the check,
                as a record without a signature does.

        Returns:
            True when the key made the signature over exactly the text.
        """
        try:
            self._public.verify(signature, text)
        except InvalidSignature:
            return False
        return True


class NoReleaseKey:
    """The check of a core that holds no public half: it refuses every signature.

    A build without the public half cannot tell a signed version from a forged one, so it trusts
    none (C50 of D-1075). PACHA keeps working, and only the offer of a new version stays empty.
    """

    def signature_holds(self, text: bytes, signature: bytes) -> bool:
        """Refuse a signature, since no key exists to check it.

        Args:
            text: What the key signed.
            signature: The signature to check.

        Returns:
            False, always.
        """
        del text, signature  # No key checks them.
        return False


def release_public_half(environment: Mapping[str, str]) -> str:
    """Choose the public half that this core checks signatures with.

    Args:
        environment: The core's environment variables.

    Returns:
        The half that the window handed the core, or ``PUBLIC_HALF`` when the window handed none,
        as in a core that runs from the source.
    """
    return environment.get(PUBLIC_HALF_VARIABLE, "") or PUBLIC_HALF


def packed_release_key(public_half: str | None = None) -> ReleaseKeyPort:
    """Make the check that this core holds, from the public half that it carries.

    Args:
        public_half: The base64 text of the public half's DER form; the half of the core's own
            environment by default (``release_public_half``).

    Returns:
        The release key, or a check that refuses every signature when the text is empty or
        unreadable. Both cases are logged, so the person who maintains the build learns why no
        version is ever offered.
    """
    if public_half is None:
        public_half = release_public_half(os.environ)
    if not public_half:
        _LOG.warning(
            "no public half of the release key is set, so PACHA refuses every version record"
        )
        return NoReleaseKey()
    try:
        return ReleaseKey.from_text(public_half)
    except UnreadableReleaseKeyError as unreadable:
        # The core must keep annotating, so a build with a damaged public half refuses versions
        # instead of failing to start (D-592).
        _LOG.error("%s, so PACHA refuses every version record", unreadable)
        return NoReleaseKey()
