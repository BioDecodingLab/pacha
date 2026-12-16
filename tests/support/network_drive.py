"""A network drive of a test, and the founding file that a founder's computer sends into it.

A network drive has no accounts, so PACHA reaches it as a folder of the computer (D-812). A test
names its own folders as the drives, behind the protocol ``NetworkDrives`` (C12 of D-1066), and
writes a founding file with the core's own writer, so the file reads as the exchange sends it
(D-581). Every name and person is invented (D-1082).
"""

import datetime as dt
import uuid
from collections.abc import Sequence
from dataclasses import dataclass, field
from pathlib import PurePath
from typing import Final

from pacha.shared_kernel.frozen import FrozenModel
from pacha.shared_kernel.identifiers import ComputerId, ComputerKeyId, OrganisationId, PersonId
from pacha.shared_kernel.record_files import (
    FORMAT_VERSION,
    Ed25519Signer,
    FirstLine,
    write_record_file,
)
from pacha.shared_kernel.records import Record, encode_record, make_record
from pacha.synchronisation import records as record_bodies
from pacha.synchronisation.domain import SHARED_FOLDER
from pacha.synchronisation.file_parts import RECORDS_FOLDER
from pacha.synchronisation.ports import NetworkDrives
from tests.support.clock import START, FakeClock
from tests.support.records import signer_for_test

ORGANISATION_NAME: Final = "Invented Cloud Forest Group"
FOUNDER_NAME: Final = "Marta Q."
PASSWORD: Final = "an-invented-drive-password"  # noqa: S105  # An invented value for a test.
"""PACHA's own password for a drive without accounts, which no file or log may hold (TC-9)."""
FOUNDER_ACCESS: Final = {
    "storage": "NetworkDrive",
    "client": None,
    "account": None,
    "login": {"user_name": "oficina", "password": PASSWORD},
}
"""The founder's access to a network drive, as the window sends it: PACHA's own login (TC-9)."""
_ORGANISATION: Final = OrganisationId(uuid.UUID("0190f2a4-7c3e-7d1a-9b2c-3d4e5f607101"))
_FOUNDER: Final = PersonId(uuid.UUID("0190f2a4-7c3e-7d1a-9b2c-3d4e5f607102"))
_COMPUTER: Final = ComputerId(uuid.UUID("0190f2a4-7c3e-7d1a-9b2c-3d4e5f607103"))


@dataclass
class FakeNetworkDrives(NetworkDrives):
    """The drives that a test names, in the order it names them.

    Attributes:
        named: The folder of each drive.
    """

    named: list[PurePath] = field(default_factory=list)

    def drives(self) -> list[PurePath]:
        """List the drives that the test named.

        Returns:
            The folders, in order.
        """
        return list(self.named)


@dataclass(frozen=True, slots=True)
class FoundingFile:
    """The parts of a founding file that a test reads or breaks.

    Attributes:
        content: The whole file, as the store holds it.
        records: The records in file order, the founding record, the organisation and the founder
            last.
    """

    content: bytes
    records: tuple[Record, ...]


def founding_file(  # noqa: PLR0913  # pylint: disable=too-many-arguments  # A test may set each part of the file.
    shared_folder: str,
    *,
    signer: Ed25519Signer | None = None,
    organisation_name: str = ORGANISATION_NAME,
    organisation: OrganisationId = _ORGANISATION,
    display_name: str | None = FOUNDER_NAME,
    trusted: Ed25519Signer | None = None,
    trusted_name: ComputerKeyId | None = None,
    before: Sequence[Record] = (),
) -> FoundingFile:
    """Write the first record file of a founder's key, which holds the founding.

    Args:
        shared_folder: The organisation's shared folder, as the first line names it.
        signer: The founder's key, which signs the file; a new key by default.
        organisation_name: The name in the Organisation record.
        organisation: The organisation that the file's records name; one invented organisation
            by default, so a test that writes two organisations gives the second its own.
        display_name: The founder's display name in her Person record; None leaves it out.
        trusted: The first trusted key that the founding record carries; the signer's by
            default, as a founding writes it.
        trusted_name: The fingerprint that the founding record gives the trusted key; that
            key's own by default.
        before: Records that come before the founding's three, such as another organisation's.

    Returns:
        The file and its records.
    """
    signer = signer_for_test() if signer is None else signer
    carried = signer if trusted is None else trusted
    founding = _founding_body(
        carried, carried.key if trusted_name is None else trusted_name, organisation
    )
    bodies = (
        (record_bodies.FOUNDING_RECORD, founding),
        (
            record_bodies.ORGANISATION,
            record_bodies.OrganisationBody(organisation=organisation, name=organisation_name),
        ),
        (
            record_bodies.PERSON,
            record_bodies.PersonBody(
                person=_FOUNDER, organisation=organisation, display_name=display_name
            ),
        ),
    )
    clock = FakeClock(START)
    made = tuple(before) + tuple(record_of(signer, *part, clock=clock) for part in bodies)
    first = FirstLine(
        format=FORMAT_VERSION,
        organisation=organisation,
        folder=shared_folder,
        key=signer.key,
        number=1,
        previous=None,
    )
    written = write_record_file(first, [encode_record(record) for record in made], signer)
    return FoundingFile(content=written.content, records=made)


def _founding_body(
    carried: Ed25519Signer, named: ComputerKeyId, organisation: OrganisationId
) -> record_bodies.FoundingBody:
    spare = signer_for_test()
    return record_bodies.FoundingBody(
        organisation=organisation,
        coordinator=_FOUNDER,
        computer=_COMPUTER,
        computer_key=named,
        computer_public_key=carried.public_key().hex(),
        spare_key=spare.key,
        spare_public_key=spare.public_key().hex(),
        join_code=False,
        client=None,
    )


def record_path(root: str, name: str = "093000-0123456789abcdef-0001.jsonl") -> str:
    """Name a record file in the shared folder of an organisation's folder, as D-582 does.

    Args:
        root: The organisation's folder «PACHA · name», from the store's root.
        name: The file's name.

    Returns:
        The file's path from the store's root.
    """
    return f"{root}/{SHARED_FOLDER}/{RECORDS_FOLDER}/2030-01-07/{name}"


def with_broken_signature(content: bytes) -> bytes:
    """Change one character of the file's signature, as a forger who lacks the key would.

    Args:
        content: A whole record file.

    Returns:
        The same file whose signature no longer checks.
    """
    marker = b'"signature":"'
    at = content.rindex(marker) + len(marker)
    flipped = b"0" if content[at : at + 1] != b"0" else b"1"
    return content[:at] + flipped + content[at + 1 :]


def record_of(
    signer: Ed25519Signer, kind: str, body: FrozenModel, *, clock: FakeClock | None = None
) -> Record:
    """Make a record of the module with the body of its type, signed into a file by ``signer``.

    Args:
        signer: The key that the record names.
        kind: The record's type, such as «Organisation».
        body: The body, as the module's model of the type.
        clock: The clock that times the record; a new one at the tests' first instant by default.

    Returns:
        The record, one second after the clock's last.
    """
    clock = FakeClock(START) if clock is None else clock
    clock.advance(dt.timedelta(seconds=1))
    fields = body.model_dump(mode="json")
    return make_record(
        clock,
        record_type=kind,
        version=record_bodies.VERSION,
        author=_FOUNDER,
        key=signer.key,
        body=fields,
    )
