"""Unit tests of the licence record that set_default_licences appends (UC-11 V4, D-265).

The service runs over fakes of its ports, so each test reads the one record it appended: its
type, its author, its key and a body that carries both licences. The record supersedes the pair
in force, which the fake view of the organisation gives.
"""

import dataclasses
import datetime as dt
import uuid
from typing import Final

from hypothesis import given
from hypothesis import strategies as st

from pacha.publication.domain import LicenceRecord
from pacha.publication.ports import PublicationPorts
from pacha.publication.records import RECORD_VERSION, LicenceBody, RecordType, licence_body
from pacha.publication.service import Publication
from pacha.shared_kernel.dtos import DefaultLicences
from pacha.shared_kernel.identifiers import ComputerKeyId, PersonId
from pacha.shared_kernel.records import Record
from tests.support.clock import START, FakeClock

COORDINATOR: Final = PersonId(uuid.UUID(int=11))
KEY: Final = ComputerKeyId("a" * 64)
NONE_SET: Final = DefaultLicences(data_licence="", media_licence="")
FIRST: Final = DefaultLicences(data_licence="CC BY 4.0", media_licence="CC BY-NC 4.0")


@dataclasses.dataclass
class _Outbox:
    acts: list[tuple[Record, ...]] = dataclasses.field(default_factory=list)

    def append(self, *records: Record) -> None:
        self.acts.append(records)


@dataclasses.dataclass(frozen=True)
class _Organisation:
    licences: DefaultLicences

    def default_licences(self) -> DefaultLicences:
        return self.licences


def _service(in_force: DefaultLicences, outbox: _Outbox) -> Publication:
    ports = PublicationPorts(
        outbox=outbox,
        clock=FakeClock(),
        key=KEY,
        organisations=_Organisation(in_force),
    )
    return Publication(ports)


def test_a_first_pair_becomes_one_licence_record_signed_by_the_coordinator() -> None:
    outbox = _Outbox()

    _service(NONE_SET, outbox).set_default_licences(COORDINATOR, "CC BY 4.0", "CC BY-NC 4.0")

    ((record,),) = outbox.acts
    assert (record.type, record.version, record.author, record.key) == (
        RecordType.LICENCE,
        RECORD_VERSION,
        COORDINATOR,
        KEY,
    )
    assert record.time == START
    assert record.body == {
        "default_data_licence": "CC BY 4.0",
        "default_media_licence": "CC BY-NC 4.0",
    }


def test_a_second_pair_carries_both_new_licences_over_the_first() -> None:
    outbox = _Outbox()

    _service(FIRST, outbox).set_default_licences(COORDINATOR, "CC0 1.0", "CC BY 4.0")

    ((record,),) = outbox.acts
    assert record.body == {"default_data_licence": "CC0 1.0", "default_media_licence": "CC BY 4.0"}


def test_a_licence_left_out_keeps_the_licence_in_force() -> None:
    licence = LicenceRecord.create(None, "CC BY 4.0", FIRST)

    assert licence == LicenceRecord("CC BY 4.0", "CC BY 4.0")


def test_a_licence_left_out_while_none_is_set_stays_empty() -> None:
    licence = LicenceRecord.create("CC BY 4.0", None, NONE_SET)

    assert licence == LicenceRecord("CC BY 4.0", None)


def test_a_given_licence_replaces_the_one_in_force() -> None:
    licence = LicenceRecord.create("CC0 1.0", "CC BY-SA 4.0", FIRST)

    assert licence == LicenceRecord("CC0 1.0", "CC BY-SA 4.0")


_LICENCES: Final = st.none() | st.text(max_size=40)


@given(data=_LICENCES, media=_LICENCES)
def test_any_licence_record_reads_back_from_its_body(data: str | None, media: str | None) -> None:
    licence = LicenceRecord(data, media)

    body = LicenceBody.model_validate(licence_body(licence))

    assert (body.default_data_licence, body.default_media_licence) == (data, media)


@given(
    given_data=_LICENCES,
    given_media=_LICENCES,
    in_force_data=st.text(max_size=40),
    in_force_media=st.text(max_size=40),
)
def test_a_record_carries_each_given_licence_and_else_the_one_in_force(
    given_data: str | None, given_media: str | None, in_force_data: str, in_force_media: str
) -> None:
    previous = DefaultLicences(data_licence=in_force_data, media_licence=in_force_media)

    licence = LicenceRecord.create(given_data, given_media, previous)

    expected_data = given_data if given_data is not None else (in_force_data or None)
    expected_media = given_media if given_media is not None else (in_force_media or None)
    assert licence == LicenceRecord(expected_data, expected_media)


def test_two_acts_get_records_of_their_own_times() -> None:
    outbox = _Outbox()
    clock = FakeClock()
    service = Publication(
        PublicationPorts(outbox=outbox, clock=clock, key=KEY, organisations=_Organisation(FIRST))
    )

    service.set_default_licences(COORDINATOR, "CC0 1.0", "CC BY 4.0")
    clock.advance(dt.timedelta(seconds=1))
    service.set_default_licences(COORDINATOR, "CC BY 4.0", "CC BY 4.0")

    first, second = (record for (record,) in outbox.acts)
    assert second.time - first.time == dt.timedelta(seconds=1)
    assert first.identifier != second.identifier
