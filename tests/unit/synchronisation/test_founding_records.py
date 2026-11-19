"""The bodies of the records that founding writes: what each holds and what each refuses."""

import datetime as dt
import json
import uuid

import pytest
from hypothesis import given
from hypothesis import strategies as st
from pydantic import ValidationError

from pacha.shared_kernel.enumerations import ClientAudience, InterfaceLanguage, Role
from pacha.shared_kernel.identifiers import (
    ClientId,
    ComputerId,
    ComputerKeyId,
    OrganisationId,
    PersonId,
    RecordId,
)
from pacha.shared_kernel.records import Record, decode_record, encode_record, new_record_id
from pacha.synchronisation import records
from pacha.synchronisation.records import RecordMaker
from tests.support.clock import START, FakeClock
from tests.support.records import uuid7

HEX = st.text(alphabet="0123456789abcdef", min_size=64, max_size=64)
UUIDS = st.builds(
    uuid7,
    st.integers(0, 2**48 - 1),
    st.integers(0, 2**12 - 1),
    st.integers(0, 2**62 - 1),
)
CLIENTS = st.builds(
    records.ClientFacts,
    client_id=st.text(min_size=1).map(ClientId),
    secret_expiry=st.none() | st.dates(),
    audience=st.none() | st.sampled_from(ClientAudience),
)
FOUNDINGS = st.builds(
    records.FoundingBody,
    organisation=UUIDS.map(OrganisationId),
    coordinator=UUIDS.map(PersonId),
    computer=UUIDS.map(ComputerId),
    computer_key=HEX.map(ComputerKeyId),
    computer_public_key=HEX,
    spare_key=HEX.map(ComputerKeyId),
    spare_public_key=HEX,
    join_code=st.booleans(),
    client=st.none() | CLIENTS,
)


def _record(body: records.FoundingBody | records.OrganisationBody) -> Record:
    maker = RecordMaker(FakeClock(), ComputerKeyId("ab" * 32))
    author = PersonId(uuid.UUID(str(new_record_id(START))))
    kind = (
        records.FOUNDING_RECORD if isinstance(body, records.FoundingBody) else records.ORGANISATION
    )
    return maker.make(kind, body, author=author)


@given(body=FOUNDINGS)
def test_a_founding_body_is_read_back_as_it_was_written(body: records.FoundingBody) -> None:
    record = _record(body)

    assert records.read_body(records.FoundingBody, record) == body


@given(body=FOUNDINGS)
def test_a_record_line_with_a_founding_body_decodes_to_the_same_body(
    body: records.FoundingBody,
) -> None:
    record = _record(body)

    decoded = decode_record(encode_record(record))

    assert records.read_body(records.FoundingBody, decoded) == body


def test_a_body_with_a_field_that_the_type_does_not_have_is_refused() -> None:
    organisation = records.OrganisationBody(organisation=OrganisationId(uuid.uuid4()), name="Group")
    record = _record(organisation)
    stuffed = record.model_copy(update={"body": {**record.body, "contact": "ana@example.org"}})

    with pytest.raises(ValidationError, match="contact"):
        records.read_body(records.OrganisationBody, stuffed)


def test_a_body_that_lacks_a_field_is_refused() -> None:
    record = _record(records.OrganisationBody(organisation=OrganisationId(uuid.uuid4()), name="G"))
    cut = record.model_copy(update={"body": {"name": "G"}})

    with pytest.raises(ValidationError, match="organisation"):
        records.read_body(records.OrganisationBody, cut)


def test_an_organisation_body_without_a_name_is_refused() -> None:
    with pytest.raises(ValidationError):
        records.OrganisationBody(organisation=OrganisationId(uuid.uuid4()), name="")


BAD_KEYS = pytest.mark.parametrize(
    "key",
    ["A" * 64, "a" * 63, "a" * 65, "g" * 64, ""],
    ids=["upper case", "63 characters", "65 characters", "not hexadecimal", "empty"],
)


@BAD_KEYS
@pytest.mark.parametrize(
    "field", ["computer_key", "computer_public_key", "spare_key", "spare_public_key"]
)
def test_a_key_is_64_lower_case_hexadecimal_characters(field: str, key: str) -> None:
    body = {
        "organisation": str(uuid.uuid4()),
        "coordinator": str(uuid.uuid4()),
        "computer": str(uuid.uuid4()),
        "computer_key": "ab" * 32,
        "computer_public_key": "cd" * 32,
        "spare_key": "ef" * 32,
        "spare_public_key": "01" * 32,
        "join_code": True,
        "client": None,
    }

    with pytest.raises(ValidationError):
        records.FoundingBody.model_validate_json(json.dumps({**body, field: key}))


def test_a_role_grant_body_keeps_an_open_end_as_none() -> None:
    body = records.RoleGrantBody(
        person=PersonId(uuid.uuid4()),
        role=Role.COORDINATOR,
        valid_from=START,
        valid_to=None,
    )
    record = RecordMaker(FakeClock(), ComputerKeyId("ab" * 32)).make(
        records.ROLE_GRANT, body, author=body.person
    )

    assert record.body["valid_to"] is None
    assert records.read_body(records.RoleGrantBody, record).valid_from == START


def test_a_person_body_carries_what_a_record_changes_but_no_full_name_and_no_contact() -> None:
    fields = set(records.PersonBody.model_fields)

    assert fields == {
        "person",
        "organisation",
        "display_name",
        "language",
        "specialties",
        "status",
        "anonymised",
    }
    assert InterfaceLanguage.SPANISH.value == "Spanish"


def test_a_derived_identifier_repeats_for_one_record_and_role() -> None:
    record = RecordId(uuid.UUID(str(new_record_id(START))))

    assert records.derived_identifier(record, "spare key") == records.derived_identifier(
        record, "spare key"
    )


@given(record=UUIDS.map(RecordId), other=UUIDS.map(RecordId))
def test_a_derived_identifier_differs_by_role_and_by_record(
    record: RecordId, other: RecordId
) -> None:
    assert records.derived_identifier(record, "computer key") != records.derived_identifier(
        record, "spare key"
    )
    if record != other:
        assert records.derived_identifier(record, "spare key") != records.derived_identifier(
            other, "spare key"
        )


def test_a_new_identifier_is_a_uuid_version_7_that_starts_with_the_clocks_time() -> None:
    clock = FakeClock()

    identifier = records.new_identifier(clock)

    assert identifier.version == 7
    milliseconds = identifier.int >> 80
    assert milliseconds == int(START.timestamp() * 1000)


def test_the_record_maker_signs_with_its_key_and_times_each_record_by_the_clock() -> None:
    clock = FakeClock()
    key = ComputerKeyId("ab" * 32)
    body = records.OrganisationBody(organisation=OrganisationId(uuid.uuid4()), name="G")
    author = PersonId(uuid.uuid4())

    record = RecordMaker(clock, key).make(records.ORGANISATION, body, author=author)
    clock.advance(dt.timedelta(minutes=5))
    later = RecordMaker(clock, key).make(records.ORGANISATION, body, author=author)

    assert (record.key, record.version, record.author) == (key, records.VERSION, author)
    assert later.time - record.time == dt.timedelta(minutes=5)
    assert record.superseded_record is None
