"""Tests of the kernel's frozen models and of the arrival key's order."""

import datetime as dt
import uuid

import pytest
from hypothesis import given
from hypothesis import strategies as st
from pydantic import ValidationError

from pacha.shared_kernel.frozen import FrozenModel
from pacha.shared_kernel.identifiers import RecordId
from pacha.shared_kernel.values import ArrivalKey


class _Sample(FrozenModel):
    count: int
    tags: frozenset[str]


def test_a_frozen_model_refuses_a_value_of_another_type() -> None:
    with pytest.raises(ValidationError):
        _Sample.model_validate({"count": "3", "tags": frozenset()})


def test_a_frozen_model_refuses_a_field_it_does_not_know() -> None:
    with pytest.raises(ValidationError):
        _Sample.model_validate({"count": 3, "tags": frozenset(), "colour": "red"})


def test_a_frozen_model_refuses_a_change_after_it_is_made() -> None:
    sample = _Sample(count=3, tags=frozenset({"a"}))

    with pytest.raises(ValidationError):
        sample.count = 4  # type: ignore[misc]  # The test checks the refusal mypy also sees.


def test_two_equal_frozen_models_make_one_member_of_a_set() -> None:
    first = _Sample(count=3, tags=frozenset({"a"}))
    second = _Sample(count=3, tags=frozenset({"a"}))

    assert {first, second} == {first}


_STAMPS = st.datetimes(timezones=st.just(dt.UTC))
_RECORDS = st.uuids().map(RecordId)


@given(st.lists(st.tuples(_STAMPS, _RECORDS), max_size=20))
def test_arrival_keys_sort_by_stamp_then_by_record(
    pairs: list[tuple[dt.datetime, uuid.UUID]],
) -> None:
    keys = [ArrivalKey(stamp=stamp, record=RecordId(record)) for stamp, record in pairs]

    assert [(key.stamp, key.record) for key in sorted(keys)] == sorted(pairs)
