"""The reading of an organisation's founding record from a record file of its shared folder.

A founder who picks a place where a folder «PACHA · name» already stands learns which
organisation the folder belongs to from the folder's founding record. PACHA trusts that record
only when the file's signature checks against the first trusted key that the record carries,
since trust in every key of the organisation starts there (D-268, D-954). The check is the Rust
check of a record file, which the exchange runs on every file it reads (D-1046). The founding
record names the organisation and the founder by identifier only (D-770), so the names come from
the Organisation and Person records that the founding signed into the same file.
"""

from collections.abc import Sequence

from pacha.shared_kernel.dtos import ExistingOrganisation
from pacha.shared_kernel.identifiers import OrganisationId, PersonId
from pacha.shared_kernel.records import Record, decode_record, fingerprint_of
from pacha.synchronisation import records as record_bodies
from pacha.synchronisation.arrival_check import FORMAT_READERS
from pacha.synchronisation.file_parts import first_line_of, record_lines_of
from pacha.synchronisation.ports import FoundingRecordReading


def founding_in(content: bytes) -> ExistingOrganisation | None:
    """Read the organisation and the founder that a record file's founding record names.

    A file counts only when it reads as a record file, holds a founding record whose first
    trusted key is the key that the file's first line names, passes the Rust check against that
    key, and keeps the line of each record that gives a name unchanged (D-953). The founder's
    full name lies in her person file, which any member may rewrite unsigned, so the founder is
    named by the display name of her signed Person record.

    Args:
        content: The file's bytes, as the cloud store holds them.

    Returns:
        The organisation's name and the founder's display name; None when the file holds no
        founding record, does not read as a record file, or fails the check (UC-46 E12).
    """
    signed = _signed_founding(content)
    if signed is None:
        return None
    founding, kept = signed
    name = _organisation_name(kept, founding.organisation)
    founder = _display_name(kept, founding.coordinator)
    if name is None or founder is None:
        return None
    return ExistingOrganisation(organisation_name=name, founder=founder)


def founding_record_in(content: bytes) -> FoundingRecordReading | None:
    """Read a record file's founding record, whether or not its signature checks.

    A person who signs up must learn why a folder stays closed: its founding record matches
    none of her join codes (UC-44 E12), or it matches one and fails the check of its founder's
    signature (UC-44 E5). The fingerprint is the SHA-256 of the record's line as the file holds
    it, the one that a join code carries (D-1092). The signature counts only under the rules of
    ``founding_in``.

    Args:
        content: The file's bytes, as the cloud store holds them.

    Returns:
        The reading of the first founding record in the file; None when the file does not read
        as a record file or holds no founding record.
    """
    try:
        lines = record_lines_of(content)
        records = [decode_record(line) for line in lines]
    except ValueError:
        return None
    for line, record in zip(lines, records, strict=True):
        if record.type != record_bodies.FOUNDING_RECORD:
            continue
        try:
            body = record_bodies.read_body(record_bodies.FoundingBody, record)
        except ValueError:
            return None
        named = founding_in(content)
        return FoundingRecordReading(
            fingerprint=fingerprint_of(line),
            organisation=body.organisation,
            organisation_name=_organisation_name(records, body.organisation),
            signature_valid=named is not None,
            founder_key=bytes.fromhex(body.computer_public_key),
        )
    return None


def _signed_founding(
    content: bytes,
) -> tuple[record_bodies.FoundingBody, list[Record]] | None:
    """Give the founding body and the records whose lines still match, when every check holds."""
    try:
        first = first_line_of(content)
        records = [decode_record(line) for line in record_lines_of(content)]
    except ValueError:
        return None
    position = next(
        (at for at, record in enumerate(records) if record.type == record_bodies.FOUNDING_RECORD),
        None,
    )
    if position is None:
        return None
    try:
        founding = record_bodies.read_body(record_bodies.FoundingBody, records[position])
    except ValueError:
        return None
    if founding.computer_key != first.key:
        return None
    # The founding file is the first of its key's series, so it names no earlier file (D-581).
    checked = FORMAT_READERS.check(content, bytes.fromhex(founding.computer_public_key), None)
    if not checked.accepted or not checked.records_match[position]:
        return None
    kept = [record for record, match in zip(records, checked.records_match, strict=True) if match]
    return founding, kept


def _organisation_name(records: Sequence[Record], organisation: OrganisationId) -> str | None:
    for record in records:
        if record.type != record_bodies.ORGANISATION:
            continue
        try:
            body = record_bodies.read_body(record_bodies.OrganisationBody, record)
        except ValueError:
            continue
        if body.organisation == organisation:
            return body.name
    return None


def _display_name(records: Sequence[Record], person: PersonId) -> str | None:
    for record in records:
        if record.type != record_bodies.PERSON:
            continue
        try:
            body = record_bodies.read_body(record_bodies.PersonBody, record)
        except ValueError:
            continue
        if body.person == person and body.display_name is not None:
            return body.display_name
    return None
