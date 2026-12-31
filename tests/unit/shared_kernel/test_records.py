"""Tests of the record envelope, its line in a record file and its fingerprint (D-580, D-1092)."""

import datetime as dt
import hashlib
import json
import uuid

import pytest
from hypothesis import given
from hypothesis import strategies as st
from pydantic import ValidationError

from pacha.shared_kernel.identifiers import ComputerKeyId, PersonId, RecordId
from pacha.shared_kernel.records import (
    ENVELOPE_FIELDS,
    Record,
    Verdict,
    decode_record,
    encode_record,
    fingerprint_of,
    make_record,
    new_record_id,
)
from tests.support.clock import START, FakeClock
from tests.support.records import records, uuid7

_KEY = ComputerKeyId("ab" * 32)
_UNIX_EPOCH = dt.datetime(1970, 1, 1)  # noqa: DTZ001  # Hypothesis wants naive bounds and adds zones.
_AUTHOR = PersonId(uuid.UUID("6f1c2a4e-0b7d-4c55-9a3e-2d8f1b6c7e90"))
_IDENTIFIER = uuid7(1_893_922_200_000, 0x123, 0x0ABC_DEF0_1234_5678)


def _fields(**changes: object) -> dict[str, object]:
    fields: dict[str, object] = {
        "identifier": _IDENTIFIER,
        "type": "Answer",
        "version": 1,
        "author": _AUTHOR,
        "key": _KEY,
        "time": START,
        "superseded_record": None,
        "body": {"species": "tapir", "count": 2},
    }
    return fields | changes


def test_a_line_holds_the_eight_fields_of_the_envelope_in_their_order() -> None:
    record = Record.model_validate(_fields())

    line = encode_record(record)

    assert tuple(json.loads(line)) == ENVELOPE_FIELDS
    assert line.startswith(f'{{"identifier":"{_IDENTIFIER}","type":"Answer"'.encode())
    assert b'"time":"2030-01-07T09:30:00Z"' in line


def test_a_line_leaves_out_the_verdict_and_its_reason() -> None:
    record = Record.model_validate(_fields(verdict=Verdict.NOT_COUNTED, reason="key revoked"))

    line = encode_record(record)

    assert b"verdict" not in line
    assert b"key revoked" not in line


def test_a_line_keeps_text_in_utf8_and_has_no_line_end() -> None:
    record = Record.model_validate(
        _fields(body={"name": "Tapir amazónico", "note": "first\nsecond\u2028third"})
    )

    line = encode_record(record)

    assert "Tapir amazónico".encode() in line
    assert b"\n" not in line


def test_the_fingerprint_is_the_sha256_of_the_line_in_hexadecimal() -> None:
    line = encode_record(Record.model_validate(_fields()))

    assert fingerprint_of(line) == hashlib.sha256(line).hexdigest()


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("identifier", uuid.UUID("6f1c2a4e-0b7d-4c55-9a3e-2d8f1b6c7e90")),
        ("superseded_record", uuid.UUID("6f1c2a4e-0b7d-4c55-9a3e-2d8f1b6c7e90")),
        ("superseded_record", _IDENTIFIER),
        ("type", ""),
        ("version", 0),
        ("version", True),
        ("key", "AB" * 32),
        ("key", "ab" * 31),
        ("time", dt.datetime(2030, 1, 7, 9, 30)),  # noqa: DTZ001  # The refusal is the subject.
        ("time", "2030-01-07T09:30:00Z"),
        ("time", dt.datetime(9999, 12, 31, 23, 59, tzinfo=dt.timezone(dt.timedelta(hours=-5)))),
        ("body", {"ratio": float("nan")}),
        ("body", {"nested": [{"limit": float("inf")}]}),
        ("body", {"pair": (1, 2)}),
        ("reason", "key revoked"),
        ("counted_by_decision", True),
    ],
)
def test_the_envelope_refuses_a_value_that_breaks_its_rules(field: str, value: object) -> None:
    with pytest.raises(ValidationError):
        Record.model_validate(_fields(**{field: value}))


def test_a_record_that_does_not_count_needs_its_reason() -> None:
    with pytest.raises(ValidationError):
        Record.model_validate(_fields(verdict=Verdict.NOT_COUNTED))


def test_a_time_with_another_zone_becomes_the_same_instant_in_utc() -> None:
    quito = dt.timezone(dt.timedelta(hours=-5))

    record = Record.model_validate(_fields(time=dt.datetime(2030, 1, 7, 4, 30, tzinfo=quito)))

    assert record.time == START
    assert record.time.tzinfo is dt.UTC


@pytest.mark.parametrize(
    "line",
    [
        b"[1, 2]",
        b'{"identifier": "x"}',
        encode_record(Record.model_validate(_fields()))[:-1] + b',"verdict":"counts"}',
        encode_record(Record.model_validate(_fields())) + b"\n",
    ],
)
def test_reading_refuses_a_line_that_is_not_one_envelope(line: bytes) -> None:
    with pytest.raises(ValueError, match="line"):
        decode_record(line)


def test_reading_refuses_a_line_whose_envelope_breaks_a_rule() -> None:
    line = encode_record(Record.model_validate(_fields())).replace(b'"version":1', b'"version":0')

    with pytest.raises(ValidationError):
        decode_record(line)


@given(records())
def test_a_record_read_back_from_its_line_equals_the_record_written(record: Record) -> None:
    line = encode_record(record)

    read = decode_record(line)

    assert read == record
    assert encode_record(read) == line


@given(records())
def test_every_fingerprint_is_the_sha256_of_its_line_as_written(record: Record) -> None:
    line = encode_record(record)

    assert fingerprint_of(line) == hashlib.sha256(line).hexdigest()
    assert len(fingerprint_of(line)) == 64


@given(st.datetimes(min_value=_UNIX_EPOCH, timezones=st.just(dt.UTC)))
def test_a_new_identifier_is_a_uuid7_that_starts_with_its_instant(instant: dt.datetime) -> None:
    # Pylint sees no members on a NewType of UUID, so the test reads the identifier as a UUID.
    identifier = uuid.UUID(str(new_record_id(instant)))

    assert identifier.version == 7
    assert identifier.variant == uuid.RFC_4122
    assert identifier.int >> 80 == (instant - dt.datetime(1970, 1, 1, tzinfo=dt.UTC)) // (
        dt.timedelta(milliseconds=1)
    )


@pytest.mark.parametrize(
    "instant",
    [
        dt.datetime(2030, 1, 7, 9, 30),  # noqa: DTZ001  # The refusal is the subject.
        dt.datetime(1969, 12, 31, 23, 59, tzinfo=dt.UTC),
    ],
)
def test_a_new_identifier_needs_a_zoned_instant_from_1970(instant: dt.datetime) -> None:
    with pytest.raises(ValueError, match="instant"):
        new_record_id(instant)


def test_two_identifiers_of_one_instant_differ() -> None:
    assert new_record_id(START) != new_record_id(START)


def test_a_record_made_now_takes_its_time_and_identifier_from_the_trusted_clock() -> None:
    clock = FakeClock()
    clock.advance(dt.timedelta(minutes=5))
    superseded = RecordId(_IDENTIFIER)

    record = make_record(
        clock,
        record_type="Answer",
        version=2,
        author=_AUTHOR,
        key=_KEY,
        body={"species": "tapir"},
        superseded_record=superseded,
    )

    assert record.time == clock.now()
    assert record.identifier.int >> 80 == int(clock.now().timestamp() * 1000)
    assert (record.type, record.version, record.superseded_record) == ("Answer", 2, superseded)
    assert record.verdict is None
