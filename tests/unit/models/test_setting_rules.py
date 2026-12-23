"""The properties of the rules that decide which change of a model setting stands (D-832, D-841).

The property tests generate trees of changes, as two experts who change one setting on two
computers without seeing each other's change make them.
"""

import datetime as dt
import random
import uuid

import pytest
from hypothesis import example, given
from hypothesis import strategies as st

from pacha.models.setting_rules import comparison_in_force
from pacha.shared_kernel.identifiers import ModelId, RecordId
from pacha.shared_kernel.setting_chains import Change, standing_changes
from pacha.shared_kernel.values import ArrivalKey

_START = dt.datetime(2026, 3, 2, 8, 0, tzinfo=dt.UTC)
_FIRST_MODEL = ModelId(uuid.UUID(int=1))
_MODELS = st.sampled_from([ModelId(uuid.UUID(int=number)) for number in (1, 2, 3)])
_MINUTES = st.integers(min_value=0, max_value=30)


def _record(number: int) -> RecordId:
    return RecordId(uuid.UUID(int=number))


@st.composite
def _changes(draw: st.DrawFn, *, all_arrived: bool = False) -> list[Change[int]]:
    """A tree of changes: each one follows no change or an earlier one."""
    changes: list[Change[int]] = []
    for number in range(1, draw(st.integers(min_value=0, max_value=8)) + 1):
        earlier = draw(st.integers(min_value=0, max_value=number - 1))
        made_at = _START + dt.timedelta(minutes=draw(_MINUTES))
        stamp = draw(_MINUTES if all_arrived else st.none() | _MINUTES)
        arrived = (
            None
            if stamp is None
            else ArrivalKey(_START + dt.timedelta(minutes=stamp), _record(number))
        )
        refused = draw(st.booleans())
        supersedes = None if earlier == 0 else _record(earlier)
        changes.append(Change(_record(number), supersedes, made_at, arrived, refused, number))
    return changes


@given(_changes(), st.randoms(use_true_random=False))
def test_the_standing_changes_do_not_depend_on_the_order_of_the_records(
    changes: list[Change[int]], shuffler: random.Random
) -> None:
    shuffled = list(changes)
    shuffler.shuffle(shuffled)
    assert standing_changes(shuffled) == standing_changes(changes)


@given(_changes())
def test_the_standing_changes_form_one_chain_without_a_refused_change(
    changes: list[Change[int]],
) -> None:
    by_record = {change.record: change for change in changes}
    path = standing_changes(changes)
    for before, change in zip((None, *path), path, strict=False):
        followed = change.supersedes
        while followed is not None and by_record[followed].refused:
            followed = by_record[followed].supersedes
        assert not change.refused
        assert followed == (None if before is None else before.record)
    # No counted change waits after the last standing one, so no later change is dropped.
    head = path[-1].record if path else None
    for change in changes:
        followed = change.supersedes
        while followed is not None and by_record[followed].refused:
            followed = by_record[followed].supersedes
        assert change.refused or followed != head or change in path


@given(_changes(all_arrived=True), st.integers(min_value=0, max_value=8))
def test_a_change_that_arrives_last_displaces_no_standing_change(
    changes: list[Change[int]], follows: int
) -> None:
    supersedes = _record(follows) if 0 < follows <= len(changes) else None
    late = ArrivalKey(_START + dt.timedelta(hours=1), _record(99))
    last = Change(_record(99), supersedes, _START, late, refused=False, value=99)
    standing = standing_changes(changes)
    assert standing_changes([*changes, last])[: len(standing)] == standing


@given(
    st.lists(st.tuples(_MODELS, _MINUTES), max_size=5),
    st.lists(st.tuples(st.none() | _MODELS, _MINUTES), max_size=5),
)
# Two experts chose the same model for both slots, the comparison later (I-39, D-832).
@example([(_FIRST_MODEL, 0)], [(_FIRST_MODEL, 5)])
def test_the_comparison_model_is_never_the_current_one(
    chosen: list[tuple[ModelId, int]], compared: list[tuple[ModelId | None, int]]
) -> None:
    current = [
        Change(
            _record(number),
            None,
            _START + dt.timedelta(minutes=minute),
            None,
            refused=False,
            value=model,
        )
        for number, (model, minute) in enumerate(chosen, start=1)
    ]
    comparison = [
        Change(
            _record(number),
            None,
            _START + dt.timedelta(minutes=minute),
            None,
            refused=False,
            value=model,
        )
        for number, (model, minute) in enumerate(compared, start=1)
    ]
    slot = comparison_in_force(current, comparison)
    assert slot is None or not current or slot != current[-1].value


def test_the_change_that_reached_the_cloud_store_stands_over_one_that_still_waits() -> None:
    waiting = Change(_record(1), None, _START, None, refused=False, value=1)
    stamp = _START + dt.timedelta(minutes=9)
    arrived = Change(_record(2), None, stamp, ArrivalKey(stamp, _record(2)), refused=False, value=2)
    assert standing_changes([waiting, arrived]) == (arrived,)


def test_two_refused_changes_that_follow_each_other_end_the_search_for_a_predecessor() -> None:
    first = Change(_record(1), _record(2), _START, None, refused=True, value=1)
    second = Change(_record(2), _record(1), _START, None, refused=True, value=2)
    follower = Change(_record(3), _record(2), _START, None, refused=False, value=3)
    assert not standing_changes([first, second, follower])


# A model made current at the very instant it was compared counts as taken from the slot.
@pytest.mark.parametrize(("minutes_later", "slot"), [(1, _FIRST_MODEL), (0, None)])
def test_a_model_stays_in_the_slot_only_when_compared_after_it_was_current(
    minutes_later: int, slot: ModelId | None
) -> None:
    compared_at = _START + dt.timedelta(minutes=minutes_later)
    current = [
        Change(_record(1), None, _START, None, refused=False, value=_FIRST_MODEL),
        Change(
            _record(2), _record(1), _START, None, refused=False, value=ModelId(uuid.UUID(int=2))
        ),
    ]
    comparison = [Change(_record(3), None, compared_at, None, refused=False, value=_FIRST_MODEL)]
    assert comparison_in_force(current, comparison) == slot
