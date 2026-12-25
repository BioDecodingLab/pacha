"""The rules of a record file whose lines lost their body (D-953, D-957)."""

import datetime as dt
import uuid

import pytest
from hypothesis import given
from hypothesis import strategies as st

from pacha.shared_kernel.identifiers import ComputerKeyId, PersonId, RecordId
from pacha.shared_kernel.record_files import write_record_file
from pacha.shared_kernel.records import Record, decode_record, encode_record, fingerprint_of
from pacha.synchronisation import blanked_lines
from pacha.synchronisation.arrival_check import rust_file_check
from pacha.synchronisation.blanked_lines import (
    blank_records,
    blank_unchecked,
    blanked_beyond,
    difference_of,
    listed_lines_of,
    with_records_of,
)
from pacha.synchronisation.file_parts import fingerprint_of_file, with_stamps
from tests.support.record_check import first_line_for
from tests.support.records import signer_for_test

_SIGNER = signer_for_test()
_AT = dt.datetime(2030, 3, 14, 9, 0, tzinfo=dt.UTC)


def _record(number: int, text: str) -> Record:
    return Record(
        identifier=RecordId(uuid.UUID(int=(7 << 76) | (2 << 62) | number)),
        type="Message",
        version=1,
        author=PersonId(uuid.UUID(int=1)),
        key=ComputerKeyId(_SIGNER.key),
        time=_AT,
        superseded_record=None,
        body={"text": text},
    )


def _file_of(records: list[Record]) -> bytes:
    lines = [encode_record(record) for record in records]
    return write_record_file(first_line_for(_SIGNER, 1, None), lines, _SIGNER).content


@st.composite
def _files(draw: st.DrawFn) -> tuple[bytes, list[Record]]:
    texts = draw(st.lists(st.text(max_size=20), min_size=1, max_size=6))
    records = [_record(number, text) for number, text in enumerate(texts)]
    return _file_of(records), records


@given(file=_files(), data=st.data())
def test_a_blanked_file_keeps_its_fingerprint_its_signature_and_every_other_line(
    file: tuple[bytes, list[Record]], data: st.DataObject
) -> None:
    content, records = file
    going = data.draw(st.sets(st.sampled_from([record.identifier for record in records])))

    blanked = blank_records(content, lambda record: record.identifier in going)

    checked = rust_file_check(blanked, _SIGNER.public_key(), None)
    assert checked.accepted
    assert checked.fingerprint == fingerprint_of_file(content)
    assert list(checked.records_match) == [r.identifier not in going for r in records]
    lines = listed_lines_of(blanked)
    assert [line.is_blanked for line in lines] == [r.identifier in going for r in records]
    kept = [line.line for line in lines if not line.is_blanked]
    assert kept == [encode_record(r) for r in records if r.identifier not in going]
    assert [line.fingerprint for line in lines] == [
        fingerprint_of(encode_record(record)) for record in records
    ]


@given(file=_files(), data=st.data())
def test_two_blankings_give_one_file_in_either_order_and_each_copy_names_what_it_lost(
    file: tuple[bytes, list[Record]], data: st.DataObject
) -> None:
    content, records = file
    identifiers = st.sets(st.sampled_from([record.identifier for record in records]))
    one, two = data.draw(identifiers), data.draw(identifiers)

    first = blank_records(content, lambda record: record.identifier in one)
    second = blank_records(content, lambda record: record.identifier in two)
    both = blank_records(first, lambda record: record.identifier in two)

    assert both == blank_records(second, lambda record: record.identifier in one)
    difference = difference_of(first, second)
    assert difference is not None
    assert {record.identifier for record in difference.blanked_here} == one - two
    assert {record.identifier for record in difference.blanked_there} == two - one
    assert {record.identifier for record in blanked_beyond(second, first)} == two - one


def test_a_line_edited_in_any_other_way_is_no_blanked_line() -> None:
    record = _record(1, "the phone number")
    content = _file_of([record])
    edited = content.replace(b"the phone number", b"")
    renamed = blank_records(content, lambda _: True).replace(b'"version":1', b'"version": 1')

    assert difference_of(content, edited) is None
    assert difference_of(content, renamed) is None
    assert not listed_lines_of(edited)[0].is_blanked


def test_a_copy_with_other_stamps_is_no_blanked_copy_and_takes_the_held_lines() -> None:
    content = _file_of([_record(1, "the phone number")])
    held = blank_records(content, lambda _: True)
    restamped = with_stamps(content, ["another stamp"])

    assert difference_of(held, restamped) is None
    assert with_records_of(restamped, held) == with_stamps(held, ["another stamp"])


def test_another_text_over_a_blanked_line_is_no_original_of_it() -> None:
    whole = _file_of([_record(1, "a phone number"), _record(2, "a nest")])
    blanked_copy = blank_records(whole, lambda record: record.body == {"text": "a phone number"})
    forged = whole.replace(b"a phone number", b"another number")

    assert difference_of(blanked_copy, whole) is not None
    assert difference_of(blanked_copy, forged) is None


def test_a_line_too_short_for_a_record_stays_without_being_read(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    # An unsigned file of millions of empty lines would otherwise slow every exchange of each
    # computer that reads its folder (RF-5 of the threat model).
    read = []

    def _note(line: bytes) -> Record:
        read.append(line)
        return decode_record(line)

    monkeypatch.setattr(blanked_lines, "decode_record", _note)
    message = encode_record(_record(1, "a nest"))
    too_short, long_enough = b"x" * 199, b"x" * 200
    content = b"\n".join([b"", too_short, long_enough, message, b""])

    without = blank_unchecked(content, lambda _: True)

    assert set(read) == {long_enough, message}
    assert without == content.replace(b'{"text":"a nest"}', b"{}")


def test_a_record_that_its_author_signed_without_a_body_is_not_blanked() -> None:
    empty = _record(1, "").model_copy(update={"body": {}})

    (line,) = listed_lines_of(_file_of([empty]))

    assert not line.is_blanked
