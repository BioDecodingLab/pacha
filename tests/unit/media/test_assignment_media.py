"""The 2 GB floor of the local store and the plan of an assignment's media (D-593, UC-01 main.4).

A file arrives only while it leaves at least 2 GB free, so the tests sit on both sides of that
edge. The plan downloads what the open assignments lack and removes only the files that they
brought and no longer need.
"""

import uuid
from collections.abc import Mapping
from typing import Final

import pytest
from hypothesis import given
from hypothesis import strategies as st

from pacha.media.assignment_media import (
    OpenTake,
    WantedMedium,
    fits_above_floor,
    in_chunks,
    plan,
)
from pacha.media.rules import MINIMUM_FREE_BYTES
from pacha.shared_kernel.identifiers import BatchId, MediaId, PersonId, RecordId
from pacha.shared_kernel.values import Fingerprint

TEN_MB = 10 * 1024**2
NO_OPEN_ASSIGNMENT: Final[Mapping[OpenTake, list[WantedMedium]]] = {}


def _take(holder: int, batch: int, record: int = 1) -> OpenTake:
    return OpenTake(
        PersonId(uuid.UUID(int=holder)),
        BatchId(uuid.UUID(int=batch)),
        RecordId(uuid.UUID(int=record)),
    )


TAKE = _take(holder=1, batch=1)


def _medium(number: int, size: int = TEN_MB) -> WantedMedium:
    return WantedMedium(
        MediaId(uuid.UUID(int=number)),
        size,
        frozenset({Fingerprint("a" * 64)}),
    )


@pytest.mark.parametrize(
    ("free_bytes", "fits"),
    [
        (MINIMUM_FREE_BYTES + TEN_MB + 1, True),
        (MINIMUM_FREE_BYTES + TEN_MB, True),
        (MINIMUM_FREE_BYTES + TEN_MB - 1, False),
        (MINIMUM_FREE_BYTES, False),
        (MINIMUM_FREE_BYTES - 1, False),
        (0, False),
    ],
)
def test_a_file_of_10_mb_arrives_only_while_it_leaves_2_gb_free(
    free_bytes: int, *, fits: bool
) -> None:
    assert fits_above_floor(free_bytes, TEN_MB) is fits


def test_an_empty_file_still_arrives_at_exactly_2_gb_free_and_not_one_byte_below() -> None:
    assert fits_above_floor(MINIMUM_FREE_BYTES, 0)
    assert not fits_above_floor(MINIMUM_FREE_BYTES - 1, 0)


@given(free_bytes=st.integers(0, 2**45), size_bytes=st.integers(0, 2**40))
def test_a_file_that_arrives_never_leaves_less_than_2_gb_free(
    free_bytes: int, size_bytes: int
) -> None:
    fits = fits_above_floor(free_bytes, size_bytes)

    assert fits is (free_bytes - size_bytes >= MINIMUM_FREE_BYTES)


def _ids(*numbers: int) -> frozenset[MediaId]:
    return frozenset(_medium(number).id for number in numbers)


def test_the_plan_downloads_only_what_the_store_lacks_in_the_order_of_identifiers() -> None:
    needed = {TAKE: [_medium(3), _medium(1), _medium(2)]}

    made = plan(needed, brought=_ids(1, 2, 3), imported=frozenset(), held=_ids(2))

    assert made.wanted == {TAKE: (_medium(1), _medium(3))}
    assert made.removed == frozenset()


def test_the_takes_download_by_holder_then_by_batch_and_a_shared_medium_once() -> None:
    # The records' order differs from both, so a plan that read it would bring them otherwise.
    first = _take(holder=1, batch=2, record=9)
    second = _take(holder=1, batch=3, record=8)
    third = _take(holder=2, batch=1, record=7)
    needed = {
        third: [_medium(1), _medium(2)],
        second: [_medium(2), _medium(3)],
        first: [_medium(3)],
    }

    made = plan(needed, brought=_ids(1, 2, 3), imported=frozenset(), held=frozenset())

    assert list(made.wanted.items()) == [
        (first, (_medium(3),)),
        (second, (_medium(2),)),
        (third, (_medium(1),)),
    ]


def test_the_plan_removes_only_brought_media_that_no_open_assignment_needs() -> None:
    needed = {TAKE: [_medium(1)]}

    made = plan(needed, brought=_ids(1, 2), imported=frozenset(), held=_ids(1, 2))

    assert made.removed == _ids(2)
    assert made.wanted == {}


def test_without_an_open_assignment_every_brought_medium_leaves() -> None:
    made = plan(NO_OPEN_ASSIGNMENT, brought=_ids(1, 2), imported=frozenset(), held=_ids(1, 2))

    assert made.removed == _ids(1, 2)


def test_a_medium_imported_on_this_computer_never_leaves() -> None:
    made = plan(NO_OPEN_ASSIGNMENT, brought=_ids(1, 2), imported=_ids(2), held=_ids(1, 2))

    assert made.removed == _ids(1)


def test_a_held_file_that_no_take_brought_stays_and_a_missing_one_is_not_removed() -> None:
    # Medium 3 lies in the store from a card imported here before any take; medium 2 already
    # left the store at an earlier preparation.
    made = plan(NO_OPEN_ASSIGNMENT, brought=_ids(1, 2), imported=frozenset(), held=_ids(1, 3))

    assert made.removed == _ids(1)


@given(
    needs=st.frozensets(st.integers(1, 8)),
    brought=st.frozensets(st.integers(1, 8)),
    imported=st.frozensets(st.integers(1, 8)),
    held=st.frozensets(st.integers(1, 8)),
)
def test_a_removed_file_is_held_brought_unneeded_and_not_imported_here(
    needs: frozenset[int], brought: frozenset[int], imported: frozenset[int], held: frozenset[int]
) -> None:
    needed = {TAKE: [_medium(number) for number in needs]}

    made = plan(needed, brought=_ids(*brought), imported=_ids(*imported), held=_ids(*held))

    assert made.removed == _ids(*((brought & held) - imported - needs))


def test_a_long_list_of_identifiers_goes_in_parts_of_500_that_leave_none_out() -> None:
    # An annotator passes 500 photos with her fifth batch of 120, and a photo that no part names
    # would count as absent from her computer (D-769, UC-01 main.4).
    identifiers = [uuid.UUID(int=number) for number in range(1_001)]

    parts = list(in_chunks(reversed(identifiers)))

    assert [len(part) for part in parts] == [500, 500, 1]
    assert [text for part in parts for text in part] == [str(one) for one in identifiers]
