"""Unit tests of what a subscriber drops when the outbox took a record back (UC-01 E6).

The record never left this computer, so no history holds it. The subscriber must show the rows that
the other records give, as if the act had never happened, and tell nobody of a refusal (D-370).
"""

import sqlite3
from collections.abc import Iterator, Mapping

import pytest

from pacha.shared_kernel.bus import (
    Arrival,
    NeverReached,
    RecordBus,
    SendListener,
    Subscriber,
    WaitingRecord,
)
from pacha.shared_kernel.enumerations import StoreWrites
from pacha.shared_kernel.files import Module, OwnFile
from pacha.shared_kernel.identifiers import RecordId
from pacha.shared_kernel.records import Record, Verdict
from pacha.shared_kernel.values import ArrivalKey
from tests.support.bus import (
    MEMBER,
    MEMBER_NAME,
    MEMBER_REBUILT,
    History,
    StatusKeeper,
    Waiting,
    arrival,
    member_file,
    member_rows,
)
from tests.support.records import sample_record


class _Heard(StatusKeeper):
    """A status keeper that notes the verdict and the arrival key of each record it hears."""

    def __init__(self, connection: sqlite3.Connection) -> None:
        super().__init__(connection)
        self.heard: list[tuple[object, Verdict | None, ArrivalKey | None]] = []

    def handle(self, record: Record, arrival: ArrivalKey | None) -> None:
        self.heard.append((record.body["number"], record.verdict, arrival))
        super().handle(record, arrival)


class _Refusals:
    """A handler of refusals that notes what it hears."""

    def __init__(self) -> None:
        self.heard: list[Arrival] = []

    def refused(self, arrival: Arrival) -> None:
        self.heard.append(arrival)


@pytest.fixture
def own() -> Iterator[OwnFile]:
    with member_file() as file:
        yield file


@pytest.fixture
def keeper(own: OwnFile) -> _Heard:
    return _Heard(own.connection)


@pytest.fixture
def refusals() -> _Refusals:
    return _Refusals()


@pytest.fixture
def subscriber(own: OwnFile, keeper: _Heard, refusals: _Refusals) -> Subscriber:
    return Subscriber(
        Module.SYNCHRONISATION,
        own,
        {"Answer": keeper},
        rebuilt=MEMBER_REBUILT,
        refusals=refusals,
    )


def test_the_rows_of_a_record_taken_back_give_way_to_those_of_the_other_records(
    own: OwnFile, subscriber: Subscriber, keeper: _Heard, refusals: _Refusals
) -> None:
    history = History()
    waiting = Waiting(history)
    history.land(arrival(sample_record(number=1), 1))
    subscriber.catch_up(history, waiting)
    taken = sample_record(number=2)
    subscriber.take_waiting([taken])
    while_it_waited = member_rows(own.connection)
    keeper.heard.clear()

    subscriber.take_back([WaitingRecord.stored(taken)], history, waiting)

    assert while_it_waited == [(MEMBER, MEMBER_NAME, "2", None)]
    assert member_rows(own.connection) == [(MEMBER, MEMBER_NAME, "1", None)]
    # The handler hears the record without an arrival key, so no reaction takes it for an arrived
    # refusal, and then every arrived record again.
    assert keeper.heard[0] == (2, Verdict.NOT_COUNTED, None)
    assert [number for number, *_ in keeper.heard[1:]] == [1]
    assert refusals.heard == []


def test_a_second_call_and_a_record_never_applied_change_nothing(
    subscriber: Subscriber, keeper: _Heard
) -> None:
    history = History()
    waiting = Waiting(history)
    # A replay would hand this arrived record again, as it would the module's whole history.
    history.land(arrival(sample_record(number=1), 1))
    subscriber.catch_up(history, waiting)
    taken = sample_record(number=2)
    subscriber.take_waiting([taken])
    subscriber.take_back([WaitingRecord.stored(taken)], history, waiting)
    keeper.heard.clear()

    subscriber.take_back(
        [WaitingRecord.stored(taken), WaitingRecord.stored(sample_record(number=3))],
        history,
        waiting,
    )

    assert keeper.heard == []


def test_the_bus_takes_back_in_every_module_and_tells_the_listeners_of_sends(
    own: OwnFile, subscriber: Subscriber
) -> None:
    class _Listener(SendListener):
        def __init__(self) -> None:
            self.heard: list[Mapping[RecordId, NeverReached] | None] = []

        def acts_taken_back(self, records: Mapping[RecordId, NeverReached]) -> None:
            self.heard.append(records)

        def send_ended(self) -> None:
            self.heard.append(None)

    history = History()
    bus = RecordBus(history, Waiting(history))
    bus.subscribe(subscriber)
    listener = _Listener()
    bus.listen_to_sends(listener)
    taken = sample_record(number=2)
    full = NeverReached(StoreWrites.FULL)
    bus.hand_on_waiting([taken])

    bus.take_back([WaitingRecord.stored(taken)])
    bus.tell_taken_back({taken.identifier: full})
    bus.end_send()

    # No record gives the member now, so her row leaves with the act (D-770).
    assert member_rows(own.connection) == []
    assert listener.heard == [{taken.identifier: full}, None]
