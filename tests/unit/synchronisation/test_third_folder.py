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
from tests.support.moved_answers import FieldRows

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
    key = third.awaited_key()
    return [] if key is None else [key]


def test_the_act_that_arrived_first_names_the_maker_whatever_order_the_acts_land_in(
    connection: sqlite3.Connection,
) -> None:
    third = ThirdFolder(connection, FieldRows())

    _note(connection, _LOW, _THIRD_KEY, 3)
    _note(connection, _HIGH, _FIRST_KEY, 1)
    _note(connection, _MIDDLE, _SECOND_KEY, 2)

    assert _makers(third) == [_FIRST_KEY]


def test_of_two_acts_with_the_same_stamp_the_lower_record_identifier_names_the_maker(
    connection: sqlite3.Connection,
) -> None:
    third = ThirdFolder(connection, FieldRows())
    # Files of two computers may carry the same stamp, and every computer then orders their
    # acts by record identifier (D-694, D-1091).
    _note(connection, _HIGH, _SECOND_KEY, 1)

    _note(connection, _LOW, _FIRST_KEY, 1)

    assert _makers(third) == [_FIRST_KEY]


def test_an_act_handed_again_at_an_earlier_stamp_takes_its_new_place(
    connection: sqlite3.Connection,
) -> None:
    third = ThirdFolder(connection, FieldRows())
    _note(connection, _LOW, _FIRST_KEY, 3)
    _note(connection, _HIGH, _SECOND_KEY, 2)

    # The act's file moved to an earlier stamp, and the replay hands the act again (D-1091).
    _note(connection, _LOW, _FIRST_KEY, 1)

    assert _makers(third) == [_FIRST_KEY]


def test_the_signer_makes_the_folder_while_her_act_waits_and_the_store_holds_it_only_then(
    connection: sqlite3.Connection,
) -> None:
    third = ThirdFolder(connection, FieldRows())
    note_admitting_act(connection, _LOW, _FIRST_KEY, None)
    waits, admitted = _makers(third), third.admitted()

    third.mark_made()

    # The copies of the earlier answers go up before the act, so the folder comes first (UC-10 V7).
    assert (waits, admitted) == ([_FIRST_KEY], False)
    assert (_makers(third), third.admitted()) == ([], True)


def test_the_folder_of_an_act_that_lost_serves_the_act_that_she_makes_again(
    connection: sqlite3.Connection,
) -> None:
    third = ThirdFolder(connection, FieldRows(refused={_LOW}))
    note_admitting_act(connection, _LOW, _FIRST_KEY, None)
    third.mark_made()
    _note(connection, _LOW, _FIRST_KEY, 1)

    note_admitting_act(connection, _MIDDLE, _FIRST_KEY, None)

    # The store holds the folder already, so her second act waits for nothing (UC-43 E10.2).
    assert (_makers(third), third.admitted()) == ([], True)


def test_the_store_still_holds_the_folder_that_she_made_for_an_act_that_lost(
    connection: sqlite3.Connection,
) -> None:
    third = ThirdFolder(connection, FieldRows(refused={_LOW}))
    note_admitting_act(connection, _LOW, _FIRST_KEY, None)
    third.mark_made()

    _note(connection, _LOW, _FIRST_KEY, 1)

    # An answer that she gave under the act may still wait for the folder in her outbox, and it
    # would never leave if her computer took the folder as missing (UC-43 E10).
    assert (_makers(third), third.admitted()) == ([], True)


def test_an_arrived_act_names_the_maker_before_an_act_that_waits(
    connection: sqlite3.Connection,
) -> None:
    third = ThirdFolder(connection, FieldRows())
    note_admitting_act(connection, _LOW, _FIRST_KEY, None)

    _note(connection, _HIGH, _SECOND_KEY, 1)

    assert _makers(third) == [_SECOND_KEY]


def test_an_act_handed_again_as_waiting_keeps_its_arrival(connection: sqlite3.Connection) -> None:
    third = ThirdFolder(connection, FieldRows())
    _note(connection, _LOW, _FIRST_KEY, 1)

    note_admitting_act(connection, _LOW, _FIRST_KEY, None)
    _note(connection, _HIGH, _SECOND_KEY, 2)

    assert _makers(third) == [_FIRST_KEY]
