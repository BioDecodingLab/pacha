"""Unit tests of the rule that picks an annotation batch's version in force (UC-07 V9).

Each test gives the rule a set of later versions, with identifiers that fix their order, and
checks the hold off the offer and the version in force that the batch's row would show. The
property test checks that the order in which a computer received the versions changes nothing
(D-694, C52 of D-1079).
"""

import dataclasses
import datetime as dt
import uuid

import pytest
from hypothesis import given
from hypothesis import strategies as st

from pacha.annotation.batch_versions import BatchInForce, BatchVersion, in_force
from pacha.shared_kernel.identifiers import RecordId
from pacha.shared_kernel.values import ArrivalKey

# The batch's first record has the smallest identifier, since every later version is made after it.
_BATCH = RecordId(uuid.UUID(int=1))


def _id(number: int) -> RecordId:
    return RecordId(uuid.UUID(int=number))


def _release(number: int, supersedes: RecordId = _BATCH, *, counts: bool = True) -> BatchVersion:
    return BatchVersion(
        record=_id(number), supersedes=supersedes, held_off_offer=False, counts=counts
    )


def test_a_batch_with_no_later_version_keeps_its_first_record_on_the_offer() -> None:
    assert in_force([]) == BatchInForce(held_off_offer=False, record=None)


def test_a_counted_release_is_in_force_and_clears_the_hold() -> None:
    assert in_force([_release(10)]) == BatchInForce(held_off_offer=False, record=_id(10))


def test_a_lost_first_release_holds_the_batch_off_again() -> None:
    # Only a held batch is released, so the hold that the release cleared stands again.
    assert in_force([_release(10, counts=False)]) == BatchInForce(held_off_offer=True, record=None)


def test_a_lost_release_of_the_version_in_force_holds_the_batch_off_again() -> None:
    versions = [_release(10), _release(20, _id(10), counts=False)]

    assert in_force(versions) == BatchInForce(held_off_offer=True, record=_id(10))


def test_a_lost_release_leaves_a_rival_release_of_the_same_version_in_force() -> None:
    # Two coordinators released the same hold; the one that counted cleared it.
    for rival, lost in ((10, 20), (20, 10)):
        versions = [_release(rival), _release(lost, counts=False)]

        assert in_force(versions) == BatchInForce(held_off_offer=False, record=_id(rival))


def test_a_lost_release_leaves_the_version_that_replaced_it_in_force() -> None:
    versions = [_release(10, counts=False), _release(20, _id(10))]

    assert in_force(versions) == BatchInForce(held_off_offer=False, record=_id(20))


def test_a_version_that_replaces_another_comes_after_it_whatever_its_identifier() -> None:
    # One computer may write two acts in one millisecond, so the chain decides before the
    # identifiers do, through a lost version too.
    direct = [_release(30), _release(20, _id(30))]
    through_a_loss = [_release(30), _release(40, _id(30), counts=False), _release(20, _id(40))]

    assert in_force(direct).record == _id(20)
    assert in_force(through_a_loss) == BatchInForce(held_off_offer=False, record=_id(20))


def test_two_counted_rivals_leave_the_later_identifier_in_force() -> None:
    assert in_force([_release(20), _release(10)]).record == _id(20)


def test_a_lost_version_that_held_the_batch_off_puts_no_hold_back() -> None:
    held = BatchVersion(record=_id(20), supersedes=_id(10), held_off_offer=True, counts=False)

    assert in_force([_release(10), held]) == BatchInForce(held_off_offer=False, record=_id(10))


def test_a_counted_version_that_holds_the_batch_off_keeps_it_held() -> None:
    held = BatchVersion(record=_id(20), supersedes=_id(10), held_off_offer=True, counts=True)

    assert in_force([_release(10), held]) == BatchInForce(held_off_offer=True, record=_id(20))


def test_a_forged_cycle_of_versions_ends_with_no_version_in_force() -> None:
    cycle = [_release(10, _id(20)), _release(20, _id(10))]

    assert in_force(cycle) == BatchInForce(held_off_offer=False, record=None)


def _version(number: int, *, held: bool, counts: bool) -> BatchVersion:
    # Each version replaces a version with half its number, which the set may lack, or the
    # batch's first record, so the sets hold chains, rivals and unknown versions alike.
    supersedes = _id(number // 2) if number // 2 > 1 else _BATCH
    return BatchVersion(
        record=_id(number), supersedes=supersedes, held_off_offer=held, counts=counts
    )


_VERSIONS = st.lists(
    st.builds(
        _version, st.integers(min_value=2, max_value=40), held=st.booleans(), counts=st.booleans()
    ),
    min_size=1,
    max_size=8,
    unique_by=lambda version: version.record,
)


@given(versions=_VERSIONS, data=st.data())
def test_the_order_in_which_the_versions_arrive_changes_nothing(
    versions: list[BatchVersion], data: st.DataObject
) -> None:
    shuffled = data.draw(st.permutations(versions))

    assert in_force(shuffled) == in_force(versions)
    shown = in_force(versions).record
    assert shown is None or any(v.record == shown and v.counts for v in versions)


def _arrived(minute: int) -> ArrivalKey:
    # The invented hour in which each record of these tests receives its notary stamp.
    return ArrivalKey(dt.datetime(2026, 1, 1, 9, minute, tzinfo=dt.UTC), _id(minute))


def test_a_refused_release_whose_rival_is_in_force_clears_no_later_hand_back() -> None:
    counted = dataclasses.replace(_release(10), arrived=_arrived(1))
    refused = dataclasses.replace(_release(20, counts=False), arrived=_arrived(3))

    shown = in_force([counted, refused], [_arrived(2)])

    assert shown == BatchInForce(held_off_offer=True, record=_id(10))


@pytest.mark.parametrize(
    ("hold", "held"),
    [(5, False), (20, True)],
    ids=["a hold of a smaller record", "a hold of a greater record"],
)
def test_a_tie_of_stamps_is_broken_by_the_records_identifiers(hold: int, *, held: bool) -> None:
    # Every computer orders two records with one stamp by their identifiers (D-1091).
    stamp = _arrived(1).stamp
    release = dataclasses.replace(_release(10), arrived=ArrivalKey(stamp, _id(10)))

    shown = in_force([release], [ArrivalKey(stamp, _id(hold))])

    assert shown.held_off_offer is held


def test_of_two_releases_around_a_hand_back_the_later_one_decides() -> None:
    earlier = dataclasses.replace(_release(10), arrived=_arrived(1))
    later = dataclasses.replace(_release(20, _id(10)), arrived=_arrived(3))

    shown = in_force([earlier, later], [_arrived(2)])

    assert shown == BatchInForce(held_off_offer=False, record=_id(20))
