"""A record file names an organisation only through a founding record whose signature checks.

The founding record carries the first trusted key, and the Rust check of the file decides
whether that key signed it (D-268, D-954, D-1046). A record whose line changed after the
signature no longer counts (D-953), so a founding whose names were edited names nobody. The
reading for sign-up finds the same founding record whether or not its signature checks, so a
closed folder tells why it stays closed (UC-44 E5, E12).
"""

import uuid

import pytest

from pacha.shared_kernel.dtos import ExistingOrganisation
from pacha.shared_kernel.identifiers import OrganisationId, PersonId
from pacha.shared_kernel.record_files import write_record_file
from pacha.shared_kernel.records import encode_record, fingerprint_of
from pacha.synchronisation import records as record_bodies
from pacha.synchronisation.arrival_check import rust_file_check
from pacha.synchronisation.founding_check import founding_in, founding_record_in
from tests.support.network_drive import (
    FOUNDER_NAME,
    ORGANISATION_NAME,
    founding_file,
    record_of,
    with_broken_signature,
)
from tests.support.record_check import first_line_for
from tests.support.records import sample_record, signer_for_test

_SHARED = "Fauna/folder of the test/shared"
_OTHER_ORGANISATION = OrganisationId(uuid.UUID("0190f2a4-7c3e-7d1a-9b2c-3d4e5f607201"))
_OTHER_PERSON = PersonId(uuid.UUID("0190f2a4-7c3e-7d1a-9b2c-3d4e5f607202"))
_NOT_RECORD_FILES = pytest.mark.parametrize(
    "content",
    [b"", b"not a record file\n", b'{"format":1}\n{}\n', founding_file(_SHARED).content[:-1]],
    ids=["empty", "plain text", "no records", "half sent"],
)


def test_a_founding_file_names_its_organisation_and_the_founder_by_display_name() -> None:
    content = founding_file(_SHARED).content

    found = founding_in(content)

    assert found == ExistingOrganisation(organisation_name=ORGANISATION_NAME, founder=FOUNDER_NAME)


def test_a_founding_whose_signature_fails_names_nobody() -> None:
    content = with_broken_signature(founding_file(_SHARED).content)

    found = founding_in(content)

    assert found is None


def test_a_founding_that_carries_another_key_than_the_signer_names_nobody() -> None:
    content = founding_file(_SHARED, trusted=signer_for_test()).content

    found = founding_in(content)

    assert found is None


def test_a_founding_that_names_its_key_by_another_fingerprint_names_nobody() -> None:
    # The public key checks the file, but the record claims the trust of another key's name.
    content = founding_file(_SHARED, trusted_name=signer_for_test().key).content

    found = founding_in(content)

    assert found is None


def test_a_founding_that_carries_the_founder_but_was_signed_by_another_names_nobody() -> None:
    founder = signer_for_test()
    honest = founding_file(_SHARED, signer=founder).content
    forged = founding_file(_SHARED, signer=signer_for_test(), trusted=founder).content
    first_line = honest.split(b"\n", 1)[0]
    # The forger copies the honest first line, which names the founder's key, over its own.
    content = first_line + b"\n" + forged.split(b"\n", 1)[1]

    found = founding_in(content)

    assert found is None


@pytest.mark.parametrize(
    ("edited", "replacement", "before"),
    [
        (ORGANISATION_NAME.encode(), b"Another Group Entirely", 0),
        (FOUNDER_NAME.encode(), b"Someone Else", 0),
        (b'"join_code":false', b'"join_code":true ', 0),
        (b'"join_code":false', b'"join_code":true ', 1),
    ],
    ids=["organisation name", "founder name", "founding record", "founding after a record"],
)
def test_a_record_line_changed_after_the_signature_names_nobody(
    edited: bytes, replacement: bytes, before: int
) -> None:
    signer = signer_for_test()
    # With one record before it, the founding sits at position 1, so a check that read the
    # match of position 0 would accept the edited founding (D-953).
    earlier = tuple(sample_record(signer.key, number=number) for number in range(before))
    content = founding_file(_SHARED, signer=signer, before=earlier).content
    content = content.replace(edited, replacement)
    # The file itself still checks; only the edited record's line no longer matches (D-953).
    checked = rust_file_check(content, signer.public_key(), None)
    assert checked.accepted
    assert checked.records_match.count(False) == 1

    found = founding_in(content)

    assert found is None


def test_a_founder_without_a_display_name_names_nobody() -> None:
    content = founding_file(_SHARED, display_name=None).content

    found = founding_in(content)

    assert found is None


def test_a_file_without_a_founding_record_names_nobody() -> None:
    signer = signer_for_test()
    first = first_line_for(signer, 1, None, folder=_SHARED)
    content = write_record_file(first, [encode_record(sample_record(signer.key))], signer).content

    found = founding_in(content)

    assert found is None


@_NOT_RECORD_FILES
def test_a_file_that_does_not_read_as_a_record_file_names_nobody(content: bytes) -> None:
    found = founding_in(content)

    assert found is None


@_NOT_RECORD_FILES
def test_a_file_that_does_not_read_as_a_record_file_gives_no_founding_reading(
    content: bytes,
) -> None:
    reading = founding_record_in(content)

    assert reading is None


def test_the_founding_reading_passes_over_the_records_before_the_founding_record() -> None:
    signer = signer_for_test()
    written = founding_file(_SHARED, signer=signer, before=(sample_record(signer.key),))

    reading = founding_record_in(written.content)

    assert reading is not None
    assert reading.fingerprint == fingerprint_of(encode_record(written.records[1]))
    assert reading.signature_valid


def test_records_of_another_organisation_or_person_and_unread_bodies_are_passed_over() -> None:
    signer = signer_for_test()
    other_organisation = record_bodies.OrganisationBody(
        organisation=_OTHER_ORGANISATION, name="Another Group"
    )
    other_person = record_bodies.PersonBody(
        person=_OTHER_PERSON, organisation=_OTHER_ORGANISATION, display_name="Someone Else"
    )
    before = (
        sample_record(signer.key, record_type=record_bodies.ORGANISATION),
        record_of(signer, record_bodies.ORGANISATION, other_organisation),
        sample_record(signer.key, record_type=record_bodies.PERSON),
        record_of(signer, record_bodies.PERSON, other_person),
    )
    content = founding_file(_SHARED, signer=signer, before=before).content

    found = founding_in(content)

    assert found == ExistingOrganisation(organisation_name=ORGANISATION_NAME, founder=FOUNDER_NAME)


def test_a_first_founding_record_whose_body_does_not_read_names_nobody() -> None:
    signer = signer_for_test()
    unread = sample_record(signer.key, record_type=record_bodies.FOUNDING_RECORD)
    content = founding_file(_SHARED, signer=signer, before=(unread,)).content

    found = founding_in(content)

    assert found is None
