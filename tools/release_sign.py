"""Sign the installers of a version of PACHA with the release key, at a version tag.

The release job of ``.github/workflows/installers.yml`` runs this tool after the three
installers are built (C50 of D-1075, D-592). It writes one version record for each installer
(D-1097) and signs it with the private half of the release key, which only GitHub's encrypted
secrets hold (C26 of D-1066). The record names the installer by its file name, its size and its
SHA-256, so its signature signs the installer too: PACHA downloads a package only when the
signed digest equals the digest of the bytes that it received.

The private half reaches the tool only through the environment variable that
``PRIVATE_HALF_VARIABLE`` names, never as an argument, and the tool prints no part of it. The
tool also refuses to sign unless the private half belongs to the public half that the
repository holds (``PUBLIC_HALF`` in ``pacha.desktop_shell.release_key``), so a wrong secret
fails the job before any record exists. It reads each record back with the reader that PACHA
uses and checks the signature with the public half, so a record that PACHA would refuse never
leaves the job::

    PACHA_RELEASE_SIGNING_KEY=... python -m tools.release_sign --version 1.0.0 \
        --store-needs 1.0.0 --changelog CHANGELOG.md --out build/release/signed INSTALLER...
"""

import argparse
import os
import re
import sys
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, replace
from pathlib import Path
from typing import Final

from cryptography.exceptions import UnsupportedAlgorithm
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from cryptography.hazmat.primitives.serialization import load_pem_private_key

from pacha.desktop_shell.domain import LARGEST_RECORD, Version, VersionRecord, digest_of
from pacha.desktop_shell.errors import UnreadableReleaseKeyError, UnreadableVersionRecordError
from pacha.desktop_shell.release_key import PUBLIC_HALF, ReleaseKey

PRIVATE_HALF_VARIABLE: Final = "PACHA_RELEASE_SIGNING_KEY"
"""The environment variable that holds the private half, in PEM form, while the tool runs."""

RECORD_SUFFIX: Final = ".version-record.json"
"""The end of the name of a version record's file, after the name of its installer."""

# A heading of the changelog that opens a release's section: «## 1.0.0», «## [1.0.0] - date» or
# «## v1.0.0», in the forms that a changelog commonly takes. The version runs to the next
# whitespace, bracket or line end, so «## 1.1.0-rc.1» reads as «1.1.0-rc.1», which is no version,
# and a candidate's notes never sign into a release (C24 of D-1066).
_RELEASE_HEADING: Final = re.compile(r"^##\s+\[?v?(?P<version>[^\s\]]+)")
_ANY_HEADING: Final = re.compile(r"^##\s")

# A fixed text that the tool signs once and checks with the public half, so a private half that
# belongs to another key fails the job before any record exists (C26 of D-1066).
_PROBE: Final = b"pacha-release-key-probe"


class ReleaseSigningError(Exception):
    """The release cannot be signed, and the message says why without any part of the key."""


@dataclass(frozen=True, slots=True)
class SignedInstaller:
    """One installer that the tool signed.

    Attributes:
        package: The installer's file name.
        digest: The installer's SHA-256, in lower-case hexadecimal.
        record_file: The version record's file, which names the installer and carries the
            signature.
    """

    package: str
    digest: str
    record_file: Path


def load_signer(private_half: str, public_half: str) -> Ed25519PrivateKey:
    """Read the private half and check that it belongs to the public half that PACHA holds.

    Args:
        private_half: The key's PEM text, as GitHub's secret holds it.
        public_half: The base64 text of the public half's DER form, from the repository.

    Returns:
        The private half.

    Raises:
        ReleaseSigningError: When the secret is empty or no Ed25519 key, when the repository
            holds no readable public half, or when the two halves differ.
    """
    if not public_half:
        message = (
            "the repository holds no public half of the release key, so no signature could be "
            "checked; docs/contributing.md says how a person with admin rights sets it"
        )
        raise ReleaseSigningError(message)
    if not private_half.strip():
        message = "the secret holds no private half of the release key"
        raise ReleaseSigningError(message)
    try:
        signer = load_pem_private_key(private_half.encode("utf-8"), password=None)
    except (ValueError, TypeError, UnsupportedAlgorithm):
        # The reader's own message may quote a fragment of the text, so none is passed on.
        message = "the private half of the release key is no Ed25519 key in PEM form"
        raise ReleaseSigningError(message) from None
    if not isinstance(signer, Ed25519PrivateKey):
        message = "the private half of the release key is no Ed25519 key in PEM form"
        raise ReleaseSigningError(message)
    try:
        public = ReleaseKey.from_text(public_half)
    except UnreadableReleaseKeyError as unreadable:
        raise ReleaseSigningError(str(unreadable)) from unreadable
    if not public.signature_holds(_PROBE, signer.sign(_PROBE)):
        message = (
            "the private half in GitHub's secrets does not match the public half that the "
            "repository holds"
        )
        raise ReleaseSigningError(message)
    return signer


def changelog_notes(changelog: str, version: Version) -> str:
    """Take the notes of a release from the changelog's section for its version.

    Args:
        changelog: The text of ``CHANGELOG.md``, with one second-level heading for each
            release, such as «## 1.0.0» or «## [1.0.0] - 2026-11-16».
        version: The version that the record offers.

    Returns:
        The text under that heading, up to the next second-level heading.

    Raises:
        ReleaseSigningError: When no section names the version or the section is empty.
    """
    section: list[str] | None = None
    for line in changelog.splitlines():
        if section is None:
            found = _RELEASE_HEADING.match(line)
            if found is not None and _reads_as(found["version"], version):
                section = []
        elif _ANY_HEADING.match(line):
            break
        else:
            section.append(line)
    notes = "\n".join(section or []).strip()
    if not notes:
        message = f"the changelog holds no notes under a heading for version {version}"
        raise ReleaseSigningError(message)
    return notes


def _reads_as(text: str, version: Version) -> bool:
    """Tell whether the text of a heading is the version, as «1.1», «1.1.0» and «1.1.0.» are."""
    try:
        return Version.parse(text.rstrip(".")) == version
    except ValueError:
        return False


def sign_installers(  # noqa: PLR0913, PLR0917  # pylint: disable=too-many-arguments,too-many-positional-arguments  # One per input of the signing.
    signer: Ed25519PrivateKey,
    version: Version,
    store_needs: Version,
    notes: str,
    installers: Sequence[Path],
    out: Path,
) -> list[SignedInstaller]:
    """Write and sign one version record for each installer.

    The tool builds and checks every record before it writes any file, so a refused installer
    leaves the folder as it was.

    Args:
        signer: The release key's private half.
        version: The version that the installers carry.
        store_needs: The oldest version that reads every record file of the folder once this
            version is out.
        notes: What changed, in the words of the release.
        installers: The installers, each a file whose name carries its version.
        out: The folder that receives the records; it is made when it does not exist.

    Returns:
        What the tool signed, in the order of the installers.

    Raises:
        OSError: When an installer cannot be read.
        ReleaseSigningError: When a record that PACHA would refuse results, for a name that a
            record cannot carry or for notes that make the record too large.
    """
    key = ReleaseKey(signer.public_key())
    files: list[tuple[SignedInstaller, bytes]] = []
    for installer in installers:
        unsigned = VersionRecord(
            version,
            store_needs,
            notes,
            installer.name,
            installer.stat().st_size,
            digest_of(installer),
            b"",
        )
        record = replace(unsigned, signature=signer.sign(unsigned.signed_text()))
        content = record.file()
        _check_as_pacha_does(key, record, content)
        target = out / (installer.name + RECORD_SUFFIX)
        files.append((SignedInstaller(record.package, record.digest, target), content))
    out.mkdir(parents=True, exist_ok=True)
    for signed, content in files:
        signed.record_file.write_bytes(content)
    return [signed for signed, _ in files]


def _check_as_pacha_does(key: ReleaseKey, record: VersionRecord, content: bytes) -> None:
    """Read the record's file as PACHA reads it and check its signature, or refuse the release.

    Raises:
        ReleaseSigningError: When PACHA would not read the file or would not accept its
            signature.
    """
    if len(content) > LARGEST_RECORD:
        message = (
            f"the version record of {record.package} would hold {len(content)} bytes, and PACHA "
            f"reads none above {LARGEST_RECORD}"
        )
        raise ReleaseSigningError(message)
    try:
        read = VersionRecord.read(content)
    except UnreadableVersionRecordError as unreadable:
        message = f"the version record of {record.package} is no record PACHA reads: {unreadable}"
        raise ReleaseSigningError(message) from unreadable
    if read != record or not key.signature_holds(read.signed_text(), read.signature):
        message = f"the version record of {record.package} does not pass PACHA's own check"
        raise ReleaseSigningError(message)


def main(
    argv: Sequence[str] | None = None,
    environ: Mapping[str, str] | None = None,
    public_half: str = PUBLIC_HALF,
) -> int:
    """Sign the installers that the command line names.

    Args:
        argv: The command line without the program's name; the process's own by default.
        environ: The environment, which holds the private half; the process's own by default.
        public_half: The public half that the private half must match; the repository's own by
            default.

    Returns:
        0 when every installer is signed, 1 when the release is refused.
    """
    arguments = _parser().parse_args(argv)
    variables = os.environ if environ is None else environ
    try:
        version = Version.parse(arguments.version)
        store_needs = Version.parse(arguments.store_needs or arguments.version)
        signer = load_signer(variables.get(PRIVATE_HALF_VARIABLE, ""), public_half)
        notes = changelog_notes(arguments.changelog.read_text(encoding="utf-8"), version)
        signed = sign_installers(
            signer, version, store_needs, notes, arguments.installers, arguments.out
        )
    except (ReleaseSigningError, ValueError, OSError) as refused:
        sys.stderr.write(f"release_sign: {refused}\n")
        return 1
    for one in signed:
        sys.stdout.write(f"{one.package} sha256 {one.digest} signed in {one.record_file}\n")
    return 0


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Sign the installers of a version of PACHA with the release key."
    )
    parser.add_argument("--version", required=True, help="the release's version, such as 1.0.0")
    parser.add_argument(
        "--store-needs",
        help="the oldest version that reads every record file of the folder; the release's own "
        "version by default",
    )
    parser.add_argument("--changelog", type=Path, required=True, help="the file CHANGELOG.md")
    parser.add_argument(
        "--out", type=Path, required=True, help="the folder that receives the signed records"
    )
    parser.add_argument("installers", type=Path, nargs="+", help="the installers to sign")
    return parser


if __name__ == "__main__":
    sys.exit(main())
