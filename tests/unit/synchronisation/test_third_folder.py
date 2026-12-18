"""The first admitting act in arrival order names the maker of the third folder (D-1091, D-694).

Acts that admit experts and specialists to a field may land on a computer in any order, since
their files come from several computers. Each test notes the acts in another order than their
arrival and checks that the act that every computer orders first names the maker, so the same
computer makes the folder everywhere. Every act here counts; the integration tests land acts that
Annotation refuses. The keys and acts are invented, and each act's identifier sorts against its
arrival, so an order by identifier alone fails the tests.
"""

import sqlite3
import uuid
from collections.abc import Iterator
from pathlib import Path
from typing import Final

import pytest

from pacha.shared_kernel.identifiers import ComputerKeyId, RecordId
from pacha.shared_kernel.values import ArrivalKey
from pacha.synchronisation.restricted_fields import ThirdFolder, note_admitting_act
from pacha.synchronisation.tables import open_own_file
from tests.support.bus import stamp_at
from tests.support.synchronisation import EveryFieldVersionCounts

_FIRST_KEY: Final = ComputerKeyId("a" * 64)
_SECOND_KEY: Final = ComputerKeyId("b" * 64)
_THIRD_KEY: Final = ComputerKeyId("c" * 64)
_LOW: Final = RecordId(uuid.UUID("0190f2a4-0000-7000-8000-000000000001"))
_MIDDLE: Final = RecordId(uuid.UUID("0190f2a4-0000-7000-8000-000000000002"))
_HIGH: Final = RecordId(uuid.UUID("0190f2a4-0000-7000-8000-000000000003"))


@pytest.fixture(name="connection")
def _connection(tmp_path: Path) -> Iterator[sqlite3.Connection]:
    with open_own_file(tmp_path) as own, own.transaction() as connection:
        yield connection


def _note(
    connection: sqlite3.Connection, record: RecordId, key: ComputerKeyId, minute: int
) -> None:
    note_admitting_act(connection, record, key, ArrivalKey(stamp_at(minute), record))


def _makers(third: ThirdFolder) -> list[ComputerKeyId]:
    return [key for key in (_FIRST_KEY, _SECOND_KEY, _THIRD_KEY) if third.waits_for(key)]


def test_the_act_that_arrived_first_names_the_maker_whatever_order_the_acts_land_in(
    connection: sqlite3.Connection,
) -> None:
    third = ThirdFolder(connection, EveryFieldVersionCounts())

    _note(connection, _LOW, _THIRD_KEY, 3)
    _note(connection, _HIGH, _FIRST_KEY, 1)
    _note(connection, _MIDDLE, _SECOND_KEY, 2)

    assert _makers(third) == [_FIRST_KEY]


def test_of_two_acts_with_the_same_stamp_the_lower_record_identifier_names_the_maker(
    connection: sqlite3.Connection,
) -> None:
    third = ThirdFolder(connection, EveryFieldVersionCounts())
    # Files of two computers may carry the same stamp, and every computer then orders their
    # acts by record identifier (D-694, D-1091).
    _note(connection, _HIGH, _SECOND_KEY, 1)

    _note(connection, _LOW, _FIRST_KEY, 1)

    assert _makers(third) == [_FIRST_KEY]


def test_an_act_handed_again_at_an_earlier_stamp_takes_its_new_place(
    connection: sqlite3.Connection,
) -> None:
    third = ThirdFolder(connection, EveryFieldVersionCounts())
    _note(connection, _LOW, _FIRST_KEY, 3)
    _note(connection, _HIGH, _SECOND_KEY, 2)

    # The act's file moved to an earlier stamp, and the replay hands the act again (D-1091).
    _note(connection, _LOW, _FIRST_KEY, 1)

    assert _makers(third) == [_FIRST_KEY]
