"""Tests of the rule that erases a kept answer once its days in «Papelera» have passed (D-968)."""

import datetime as dt
import uuid

import pytest
from hypothesis import given
from hypothesis import strategies as st

from pacha.field_register.domain import KeptAnswer, KeptAnswerId
from pacha.field_register.recycle_bin import erased_from_bin
from pacha.shared_kernel.enumerations import FileState
from pacha.shared_kernel.identifiers import VisitId
from pacha.shared_kernel.values import Fingerprint

# The coordinator answered «no» at 10:00 UTC on 4 November 2026 (an invented time).
BINNED = dt.datetime(2026, 11, 4, 10, 0, tzinfo=dt.UTC)
SONG = Fingerprint("5a" * 32)
DAYS = 30


def _kept(
    state: FileState = FileState.IN_THE_RECYCLE_BIN,
    since: dt.datetime | None = BINNED,
    text: str | None = "Rain since dawn",
) -> KeptAnswer:
    return KeptAnswer(
        id=KeptAnswerId(uuid.UUID(int=0x51)),
        question="Observaciones",
        text=text,
        recording=SONG,
        file_state=state,
        file_state_since=since,
        visit=VisitId(uuid.UUID(int=0x80CF)),
    )


@pytest.mark.parametrize(
    "waited",
    [dt.timedelta(days=29), dt.timedelta(days=30) - dt.timedelta(microseconds=1)],
    ids=["29 days", "a moment before 30 days"],
)
def test_an_answer_waits_in_the_bin_until_its_thirty_days_have_passed(
    waited: dt.timedelta,
) -> None:
    assert erased_from_bin(_kept(), BINNED + waited, DAYS) is None


@pytest.mark.parametrize(
    "waited", [dt.timedelta(days=30), dt.timedelta(days=31)], ids=["30 days", "31 days"]
)
def test_an_answer_erases_once_its_thirty_days_in_the_bin_have_passed(
    waited: dt.timedelta,
) -> None:
    kept = _kept()

    left = erased_from_bin(kept, BINNED + waited, DAYS)

    assert left is not None
    assert (left.file_state, left.file_state_since) == (
        FileState.ERASED,
        dt.datetime(2026, 12, 4, 10, 0, tzinfo=dt.UTC),
    )
    assert (left.text, left.recording, left.question, left.visit) == (
        None,
        SONG,
        kept.question,
        kept.visit,
    )


def test_the_bin_s_setting_decides_the_days() -> None:
    kept = _kept()
    after_ten_days = BINNED + dt.timedelta(days=10)

    assert erased_from_bin(kept, after_ten_days, 30) is None
    left = erased_from_bin(kept, after_ten_days, 10)
    assert left is not None
    assert left.file_state_since == after_ten_days


@pytest.mark.parametrize("state", [FileState.AVAILABLE, FileState.LOST])
def test_an_answer_outside_the_bin_stays_as_it_is(state: FileState) -> None:
    # An answer restored from the bin before its days ended is available again (D-968).
    kept = _kept(state=state)

    assert erased_from_bin(kept, BINNED + dt.timedelta(days=31), DAYS) is None


def test_an_erased_answer_that_holds_a_text_loses_it_and_keeps_its_date() -> None:
    erased_on = BINNED + dt.timedelta(days=30)
    kept = _kept(state=FileState.ERASED, since=erased_on)

    left = erased_from_bin(kept, erased_on + dt.timedelta(days=200), DAYS)

    assert left is not None
    assert (left.file_state, left.file_state_since, left.text) == (
        FileState.ERASED,
        erased_on,
        None,
    )


def test_an_erased_answer_without_a_text_stays_as_it_is() -> None:
    kept = _kept(state=FileState.ERASED, text=None)

    assert erased_from_bin(kept, BINNED + dt.timedelta(days=31), DAYS) is None


def test_a_binned_answer_without_its_time_stays_in_the_bin() -> None:
    kept = _kept(since=None)

    assert erased_from_bin(kept, BINNED + dt.timedelta(days=31), DAYS) is None


def test_a_bin_of_fewer_than_zero_days_is_refused() -> None:
    with pytest.raises(ValueError, match="zero days or more, not -1"):
        erased_from_bin(_kept(), BINNED, -1)


def test_a_bin_of_zero_days_erases_at_once() -> None:
    left = erased_from_bin(_kept(), BINNED, 0)

    assert left is not None
    assert (left.file_state, left.file_state_since) == (FileState.ERASED, BINNED)


@given(
    waited=st.timedeltas(min_value=dt.timedelta(0), max_value=dt.timedelta(days=400)),
    later=st.timedeltas(min_value=dt.timedelta(0), max_value=dt.timedelta(days=400)),
    days=st.integers(min_value=0, max_value=365),
)
def test_every_computer_writes_the_same_erasure_whenever_it_runs(
    waited: dt.timedelta, later: dt.timedelta, days: int
) -> None:
    # Two computers run the bin at different times; each erases or waits by the bin's days alone.
    kept = _kept()

    first = erased_from_bin(kept, BINNED + waited, days)
    second = erased_from_bin(kept, BINNED + waited + later, days)

    assert (first is not None) == (waited >= dt.timedelta(days=days))
    if first is not None:
        assert second == first
        assert erased_from_bin(first, BINNED + waited + later, days) is None
