"""The rules of «Papelera»: which change a state allows, which needs a reason, and its last day.

``tests/integration/media/test_change_file_state.py`` runs the operation over Media's own file, and
``test_recycle_bin_emptying.py`` beside it runs the emptying after an exchange.
"""

import datetime as dt

import pytest

from pacha.media.recycle_bin import has_waited, reason_to_keep
from pacha.shared_kernel.enumerations import FileState
from tests.support.clock import START

AVAILABLE, BIN, ERASED = FileState.AVAILABLE, FileState.IN_THE_RECYCLE_BIN, FileState.ERASED
RETAINED = FileState.RETAINED
IN_USE = {AVAILABLE, FileState.UNVERIFIED, FileState.UNREADABLE}
ALLOWED = {(state, target) for state in IN_USE for target in (BIN, ERASED, RETAINED)} | {
    (BIN, AVAILABLE),
    (BIN, ERASED),
}


@pytest.mark.parametrize("target", FileState)
@pytest.mark.parametrize("present", FileState)
def test_a_file_takes_only_the_states_that_the_table_allows(
    present: FileState, target: FileState
) -> None:
    reason = None if target is AVAILABLE else "shows a face"

    if (present, target) in ALLOWED:
        assert reason_to_keep([present], target, reason) == reason
        return
    with pytest.raises(ValueError, match=f"no file goes from {present.value} to {target.value}"):
        reason_to_keep([present], target, reason)


def test_one_file_whose_state_forbids_the_change_refuses_the_act_on_all() -> None:
    with pytest.raises(ValueError, match="no file goes from erased to in the recycle bin"):
        reason_to_keep([AVAILABLE, ERASED], BIN, "blurred")


@pytest.mark.parametrize("target", [BIN, ERASED, RETAINED])
@pytest.mark.parametrize("reason", [None, "", "  "])
def test_a_file_that_leaves_use_needs_a_reason(target: FileState, reason: str | None) -> None:
    with pytest.raises(ValueError, match="needs a reason"):
        reason_to_keep([BIN, AVAILABLE] if target is ERASED else [AVAILABLE], target, reason)


def test_the_emptying_of_the_bin_records_no_reason() -> None:
    assert reason_to_keep([BIN], ERASED, None) is None


def test_a_restore_takes_no_reason() -> None:
    with pytest.raises(ValueError, match="takes no reason"):
        reason_to_keep([BIN], AVAILABLE, "the face was a statue")


@pytest.mark.parametrize(
    ("waited", "due"),
    [
        (dt.timedelta(days=30) - dt.timedelta(microseconds=1), False),
        (dt.timedelta(days=30), True),
        (dt.timedelta(days=31), True),
    ],
    ids=["the last instant of day 30", "30 days in full", "31 days"],
)
def test_a_file_stays_in_the_bin_until_its_days_have_passed_in_full(
    waited: dt.timedelta, *, due: bool
) -> None:
    assert has_waited(START, START + waited, days=30) is due
