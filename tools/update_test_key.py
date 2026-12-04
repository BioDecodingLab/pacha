"""Make the throwaway release key of the update test (D-592, C50 of D-1075).

The update test installs version 0.1.1 over version 0.1.0 with the real window, the real packed
core and the real release check. The check accepts only a record that the public half signed, and
the repository's public half belongs to a key that only GitHub's secrets hold (C26 of D-1066), so
the test makes a key of its own. ``scripts/installer.sh`` runs this tool, puts the public half into
the two test installers' resources and hands the private half to the test, which signs the
version record that the installed PACHA then checks::

    python -m tools.update_test_key build/installer/update-test

The key lives in that folder and nowhere else, and it ships in no installer that a person
downloads: the shipped installer carries the repository's public half.
"""

import base64
import sys
from collections.abc import Sequence
from pathlib import Path
from typing import Final

from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from cryptography.hazmat.primitives.serialization import Encoding, PublicFormat

PUBLIC_HALF_FILE: Final = "public-half.txt"
"""The file for the installer's resources: the base64 text of the public half's DER form."""

SEED_FILE: Final = "seed.hex"
"""The file for the test: the 32 bytes of the private half, in hexadecimal."""

_USAGE_ERROR: Final = 2


def make_key(folder: Path) -> None:
    """Make a key and write its two halves into a folder.

    Args:
        folder: Where the files go; the tool creates it when it is missing.
    """
    folder.mkdir(parents=True, exist_ok=True)
    private = Ed25519PrivateKey.generate()
    der = private.public_key().public_bytes(Encoding.DER, PublicFormat.SubjectPublicKeyInfo)
    (folder / PUBLIC_HALF_FILE).write_text(base64.b64encode(der).decode("ascii"), encoding="ascii")
    seed = private.private_bytes_raw()
    (folder / SEED_FILE).write_text(seed.hex(), encoding="ascii")


def main(arguments: Sequence[str]) -> int:
    """Make the key in the folder that the one argument names.

    Args:
        arguments: The folder.

    Returns:
        0 after the key is written, 2 when the call does not name exactly one folder.
    """
    if len(arguments) != 1:
        sys.stderr.write("usage: python -m tools.update_test_key FOLDER\n")
        return _USAGE_ERROR
    make_key(Path(arguments[0]))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
