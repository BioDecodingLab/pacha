"""Unit tests of the bus's handler of refusals and of the copies that reuse an identifier.

A module may name a handler of refusals, which hears each refused record that no handler of its
type takes and each copy that reused an identifier (D-370, D-583). Every other module keeps its
declaration and never hears a reused copy (C13 of D-1066). Each test writes a module file in
memory, so each test owns its data.
"""

import sqlite3
from collections.abc import Iterator

import pytest

from pacha.shared_kernel.bus import Arrival, Reactions, ReusedCopy, Subscriber
from pacha.shared_kernel.files import Module, OwnFile, TablesOutcome
from pacha.shared_kernel.records import Record, Verdict
from pacha.shared_kernel.values import ArrivalKey
from tests.support.bus import REBUILT, History, Waiting, arrival, ledger_tables
from tests.support.records import sample_record

_FILES = ReusedCopy(counted_in="shared/records/a.jsonl", kept_in="shared/records/b.jsonl")


class _Heard:
    """Remembers what reached it, by the record's type and whether it came as a refusal."""

    def __init__(self) -> None:
        self.heard: list[tuple[str, str, bool]] = []

    def handle(self, record: Record, arrival_key: ArrivalKey | None) -> None:
        del arrival_key  # The test reads the record alone.
        self.heard.append(("type", record.type, False))

    def refused(self, refused: Arrival) -> None:
        self.heard.append(("refusals", refused.record.type, refused.reused is not None))


@pytest.fixture
def own() -> Iterator[OwnFile]:
    connection = sqlite3.connect(":memory:")
    for statement in ledger_tables(Module.ANNOTATION).statements:
        connection.execute(statement)
    with OwnFile(connection, TablesOutcome.CREATED) as file:
        yield file


def _reused(record: Record, minute: int) -> Arrival:
    refused = arrival(record, minute, Verdict.NOT_COUNTED)
    return Arrival(refused.key, refused.record, refused.fingerprint, _FILES)


def _catch_up(subscriber: Subscriber, *arrivals: Arrival) -> None:
    history = History()
    history.land(*arrivals)
    subscriber.catch_up(history, Waiting(history))


def test_the_handler_of_refusals_hears_what_no_handler_of_its_type_takes(own: OwnFile) -> None:
    heard = _Heard()
    subscriber = Subscriber(
        Module.ANNOTATION, own, {"Answer": heard}, rebuilt=REBUILT, refusals=heard
    )

    _catch_up(
        subscriber,
        arrival(sample_record(record_type="Answer", number=1), 1, Verdict.NOT_COUNTED),
        arrival(sample_record(record_type="RoleGrant", number=2), 2, Verdict.NOT_COUNTED),
        arrival(sample_record(record_type="RoleGrant", number=3), 3),
        _reused(sample_record(record_type="Answer", number=4), 4),
    )

    # A refused Answer reaches its own handler; a counted RoleGrant reaches nobody.
    assert heard.heard == [
        ("type", "Answer", False),
        ("refusals", "RoleGrant", False),
        ("refusals", "Answer", True),
    ]
    assert subscriber.checkpoint is not None
    assert subscriber.checkpoint.stamp == arrival(sample_record(), 4).key.stamp


def test_a_module_without_a_handler_of_refusals_never_hears_a_reused_copy(own: OwnFile) -> None:
    heard = _Heard()
    subscriber = Subscriber(Module.ANNOTATION, own, {"Answer": heard}, rebuilt=REBUILT)
    reused = _reused(sample_record(record_type="Answer", number=1), 1)

    _catch_up(subscriber, reused)

    # The handler of Answer would take the copy for the counted record of its identifier.
    assert not heard.heard
    assert subscriber.checkpoint == reused.key


def test_a_module_without_a_handler_of_refusals_keeps_the_declaration_of_earlier_versions() -> None:
    heard = _Heard()
    earlier = '{"handlers": {"Answer": "tests.unit.shared_kernel.test_bus_refusals._Heard"}, '
    earlier += '"rebuilt": {}}'

    declared = Reactions.of({"Answer": heard}, {})
    with_refusals = Reactions.of({"Answer": heard}, {}, heard)

    # An unchanged text means no replay of that module at the first start of this version.
    assert declared.to_json() == earlier
    assert Reactions.from_json(earlier) == declared
    assert with_refusals.refusals == "tests.unit.shared_kernel.test_bus_refusals._Heard"
    assert Reactions.from_json(with_refusals.to_json()) == with_refusals


def test_an_arrival_refuses_a_reused_copy_that_counts() -> None:
    counted = arrival(sample_record(), 1)

    with pytest.raises(ValueError, match="never counts"):
        Arrival(counted.key, counted.record, counted.fingerprint, _FILES)


def test_a_vacated_place_reaches_no_handler_and_moves_the_checkpoint(own: OwnFile) -> None:
    heard = _Heard()
    subscriber = Subscriber(
        Module.ANNOTATION, own, {"Answer": heard}, rebuilt=REBUILT, refusals=heard
    )
    counted = arrival(sample_record(record_type="Answer", number=1), 1)
    place = arrival(sample_record(record_type="Answer", number=1), 2)
    vacated = Arrival(place.key, place.record, place.fingerprint, vacated=True)

    _catch_up(subscriber, counted, vacated)

    # The place carries the record as it counts now, which its handler heard at its own key.
    assert heard.heard == [("type", "Answer", False)]
    assert subscriber.checkpoint == vacated.key


def test_an_arrival_refuses_a_vacated_place_that_names_a_reused_copy() -> None:
    refused = arrival(sample_record(), 1, Verdict.NOT_COUNTED)

    with pytest.raises(ValueError, match="holds no copy"):
        Arrival(refused.key, refused.record, refused.fingerprint, _FILES, vacated=True)
