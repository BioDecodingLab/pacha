"""The rules that pick a card's deployment and a period's entries from a station's entries.

The scene is the one of UC-14 V11 with invented labels: CAM 301 at ST22 was placed on
27 February 2026, revised on 28 March and 7 May, retrieved on 2 July and placed again on 3 July.
"""

import datetime as dt
from typing import Final

from hypothesis import given
from hypothesis import strategies as st

from pacha.field_register.domain import Entry
from pacha.field_register.entries import entries_around, entries_in, entry_order
from pacha.shared_kernel.enumerations import VisitAction
from tests.support.card_entries import FIRST_PHOTO, entry_id, station_entries
from tests.support.field_register import UTC_MINUS_5, entry, typed_time

AT_MINUS_5: Final = dt.timezone(UTC_MINUS_5)


def _numbers(entries: list[Entry]) -> list[int]:
    """Give the scene's numbers of the entries, in their order."""
    return [int(e.identifier.rsplit("-", 1)[1]) for e in entries]


def _at(year: int, month: int, day: int, hour: int, minute: int = 0) -> dt.datetime:
    """Give a photo's time at the station, on UTC minus five."""
    return dt.datetime(year, month, day, hour, minute, tzinfo=AT_MINUS_5)


def test_a_card_after_the_placement_gets_its_whole_deployment_in_visit_order() -> None:
    proposed = entries_around(station_entries(), FIRST_PHOTO, UTC_MINUS_5)
    assert _numbers(proposed) == [1, 2, 3, 4]


def test_a_card_of_the_next_deployment_leaves_the_first_one_out() -> None:
    later = [
        *station_entries(),
        entry(6, VisitAction.RETRIEVAL, typed_time(2026, 9, 1, 9, 0), camera_label="CAM 301"),
    ]
    assert _numbers(entries_around(later, _at(2026, 7, 4, 8), UTC_MINUS_5)) == [5, 6]


def test_photos_taken_before_the_typed_placement_still_find_the_deployment() -> None:
    # The camera may photograph the team a few minutes before the technician types the time.
    first = _at(2026, 2, 27, 9, 10)
    assert _numbers(entries_around(station_entries(), first, UTC_MINUS_5)) == [1, 2, 3, 4]


def test_no_visit_after_the_first_photo_proposes_nothing() -> None:
    # Only the placement of 3 July follows a photo of 4 July, and a placement takes no card out.
    assert entries_around(station_entries(), _at(2026, 7, 4, 8), UTC_MINUS_5) == []


def test_a_visit_at_the_first_photos_own_moment_took_no_card_of_it() -> None:
    revision = _at(2026, 3, 28, 10)
    proposed = entries_around(station_entries(), revision, UTC_MINUS_5)
    assert _numbers(proposed) == [1, 2, 3, 4]
    after_retrieval = _at(2026, 7, 2, 11, 30)
    assert entries_around(station_entries(), after_retrieval, UTC_MINUS_5) == []


def test_two_cameras_at_the_station_propose_one_deployment_each() -> None:
    other = [
        entry(7, VisitAction.PLACEMENT, typed_time(2026, 2, 20, 9, 0), camera_label="CAM 302"),
        entry(8, VisitAction.RETRIEVAL, typed_time(2026, 4, 1, 9, 0), camera_label="CAM 302"),
    ]
    proposed = entries_around([*station_entries(), *other], FIRST_PHOTO, UTC_MINUS_5)
    assert _numbers(proposed) == [7, 1, 2, 8, 3, 4]


def test_a_camera_placed_after_the_visit_that_took_the_card_out_proposes_nothing() -> None:
    # CAM 305 came to the station the next January, long after the revision of 28 March took
    # the card out, so it never held the card (D-683).
    later_camera = [
        entry(7, VisitAction.PLACEMENT, typed_time(2027, 1, 10, 9, 0), camera_label="CAM 305"),
        entry(8, VisitAction.RETRIEVAL, typed_time(2027, 4, 1, 9, 0), camera_label="CAM 305"),
    ]
    proposed = entries_around([*station_entries(), *later_camera], FIRST_PHOTO, UTC_MINUS_5)
    assert _numbers(proposed) == [1, 2, 3, 4]


def test_a_camera_placed_again_at_its_retrieval_proposes_only_the_deployment_it_closed() -> None:
    # One visit retrieves the camera and places it again, typing both entries at 11:30 on 2 July.
    replaced = [
        *(e for e in station_entries() if e.action is not VisitAction.PLACEMENT),
        entry(1, VisitAction.PLACEMENT, typed_time(2026, 2, 27, 9, 15), camera_label="CAM 301"),
        entry(5, VisitAction.PLACEMENT, typed_time(2026, 7, 2, 11, 30), camera_label="CAM 301"),
        entry(6, VisitAction.RETRIEVAL, typed_time(2026, 9, 1, 9, 0), camera_label="CAM 301"),
    ]
    proposed = entries_around(replaced, _at(2026, 6, 1, 9), UTC_MINUS_5)
    assert _numbers(proposed) == [1, 2, 3, 4]


def test_a_revision_after_the_retrieval_stays_out_of_the_deployment() -> None:
    retrieved = [
        entry(1, VisitAction.PLACEMENT, typed_time(2026, 1, 1, 9, 0), camera_label="CAM 301"),
        entry(2, VisitAction.RETRIEVAL, typed_time(2026, 3, 1, 9, 0), camera_label="CAM 301"),
        entry(3, VisitAction.REVISION, typed_time(2026, 4, 1, 9, 0), camera_label="CAM 301"),
    ]
    assert _numbers(entries_around(retrieved, _at(2026, 1, 15, 9), UTC_MINUS_5)) == [1, 2]


def test_a_relocation_ends_the_deployment_that_it_closes() -> None:
    relocated = [
        entry(1, VisitAction.PLACEMENT, typed_time(2026, 1, 1, 9, 0), camera_label="CAM 301"),
        entry(2, VisitAction.RELOCATION, typed_time(2026, 3, 1, 9, 0), camera_label="CAM 301"),
        entry(3, VisitAction.REVISION, typed_time(2026, 4, 1, 9, 0), camera_label="CAM 301"),
    ]
    assert _numbers(entries_around(relocated, _at(2026, 1, 15, 9), UTC_MINUS_5)) == [1, 2]


def test_a_placement_after_a_revision_starts_a_new_deployment() -> None:
    replaced = [
        entry(1, VisitAction.PLACEMENT, typed_time(2026, 1, 1, 9, 0), camera_label="CAM 301"),
        entry(2, VisitAction.REVISION, typed_time(2026, 2, 1, 9, 0), camera_label="CAM 301"),
        entry(3, VisitAction.PLACEMENT, typed_time(2026, 3, 1, 9, 0), camera_label="CAM 301"),
        entry(4, VisitAction.REVISION, typed_time(2026, 4, 1, 9, 0), camera_label="CAM 301"),
    ]
    assert _numbers(entries_around(replaced, _at(2026, 3, 15, 9), UTC_MINUS_5)) == [3, 4]


def test_a_camera_whose_entries_begin_with_a_revision_still_proposes_its_deployment() -> None:
    # The placement predates the organisation's form, so the register lacks it (rule 3 of D-652).
    unplaced = [e for e in station_entries() if e.action is not VisitAction.PLACEMENT]
    assert _numbers(entries_around(unplaced, FIRST_PHOTO, UTC_MINUS_5)) == [2, 3, 4]


def test_two_visits_typed_at_one_moment_list_in_the_order_the_phone_created_them() -> None:
    typed = typed_time(2026, 5, 7, 10, 0)
    created_first = dt.datetime(2026, 5, 7, 15, 5, tzinfo=dt.UTC)
    created_last = created_first + dt.timedelta(minutes=15)
    same_moment = [
        entry(8, VisitAction.REVISION, typed, camera_label="CAM 301", created_at=created_last),
        entry(9, VisitAction.REVISION, typed, camera_label="CAM 301", created_at=created_first),
    ]
    kept = entries_in(same_moment, dt.date(2026, 5, 7), dt.date(2026, 5, 7), UTC_MINUS_5)
    assert _numbers(kept) == [9, 8]


def test_two_visits_typed_and_created_at_one_moment_list_by_their_identifiers() -> None:
    typed = typed_time(2026, 5, 7, 10, 0)
    same_moment = [
        entry(9, VisitAction.REVISION, typed, camera_label="CAM 301"),
        entry(8, VisitAction.REVISION, typed, camera_label="CAM 301"),
    ]
    kept = entries_in(same_moment, dt.date(2026, 5, 7), dt.date(2026, 5, 7), UTC_MINUS_5)
    assert _numbers(kept) == [8, 9]


def test_a_swap_ends_the_deployment_that_it_closes() -> None:
    swapped = [
        entry(1, VisitAction.PLACEMENT, typed_time(2026, 2, 27, 9, 15), camera_label="CAM 301"),
        entry(2, VisitAction.SWAP, typed_time(2026, 3, 28, 10, 0), camera_label="CAM 301"),
        entry(3, VisitAction.REVISION, typed_time(2026, 5, 7, 10, 0), camera_label="CAM 301"),
    ]
    assert _numbers(entries_around(swapped, FIRST_PHOTO, UTC_MINUS_5)) == [1, 2]
    assert _numbers(entries_around(swapped, _at(2026, 4, 1, 9), UTC_MINUS_5)) == [3]


def test_an_entry_without_a_typed_time_takes_the_time_its_phone_created_it() -> None:
    created = dt.datetime(2026, 3, 28, 15, 5, tzinfo=dt.UTC)
    untyped = entry(2, VisitAction.REVISION, None, camera_label="CAM 301", created_at=created)
    placed = entry(1, VisitAction.PLACEMENT, typed_time(2026, 2, 27, 9, 15), camera_label="CAM 301")
    assert _numbers(entries_around([untyped, placed], FIRST_PHOTO, UTC_MINUS_5)) == [1, 2]
    assert entries_around([untyped, placed], created, UTC_MINUS_5) == []


def test_a_period_keeps_both_of_its_end_days() -> None:
    kept = entries_in(station_entries(), dt.date(2026, 5, 7), dt.date(2026, 7, 2), UTC_MINUS_5)
    assert _numbers(kept) == [3, 4]


def test_a_period_leaves_out_the_days_beside_it() -> None:
    kept = entries_in(station_entries(), dt.date(2026, 5, 8), dt.date(2026, 7, 1), UTC_MINUS_5)
    assert kept == []


def test_a_period_judges_an_untyped_entry_by_its_local_day() -> None:
    # Created at 03:00 UTC on 8 May, which is still 7 May at the station, on UTC minus five.
    created = dt.datetime(2026, 5, 8, 3, 0, tzinfo=dt.UTC)
    late = entry(9, VisitAction.REVISION, None, camera_label="CAM 301", created_at=created)
    kept = entries_in([late], dt.date(2026, 5, 7), dt.date(2026, 5, 7), UTC_MINUS_5)
    assert [e.id for e in kept] == [entry_id(9)]


@given(st.permutations(station_entries()), st.integers(min_value=0, max_value=200))
def test_the_proposal_never_depends_on_the_order_of_the_read(
    entries: list[Entry], days: int
) -> None:
    first = _at(2026, 2, 1, 0) + dt.timedelta(days=days)
    proposed = entries_around(entries, first, UTC_MINUS_5)
    assert proposed == entries_around(station_entries(), first, UTC_MINUS_5)
    assert proposed == sorted(proposed, key=lambda e: entry_order(e, UTC_MINUS_5))
    # A proposal is one camera's run of entries that a placement opens, or nothing.
    assert not proposed or proposed[0].action is VisitAction.PLACEMENT
