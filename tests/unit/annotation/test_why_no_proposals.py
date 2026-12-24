"""Unit tests of the reason that a sequence with no proposal shows (UC-52 V9, D-833).

The runs that listed the sequence and the current models decide the reason, so each case gives
both and reads the one value.
"""

import pytest

from pacha.annotation.consulting import why_no_proposals
from pacha.shared_kernel.enumerations import InferenceRunState, NoProposalsReason, StopReason
from pacha.shared_kernel.views import CoveringRun


def _run(
    state: InferenceRunState,
    stop_reason: StopReason | None = None,
    *,
    in_use: bool = True,
    covered: bool | None = None,
) -> CoveringRun:
    """Give one run over the sequence, which by default read it once it finished."""
    return CoveringRun(
        state=state,
        stop_reason=stop_reason,
        ran_model_in_use=in_use,
        covered=state is InferenceRunState.FINISHED if covered is None else covered,
    )


_CANCELLED_RUN = _run(InferenceRunState.FAILED, StopReason.CANCELLED)
_EARLIER_FINISHED_RUN = _run(InferenceRunState.FINISHED, in_use=False)


@pytest.mark.parametrize(
    ("runs", "a_run_follows_an_import", "reason"),
    [
        ([], True, NoProposalsReason.IMPORTED_BEFORE_AUTOMATIC_RUN),
        ([], False, NoProposalsReason.WAITING_FOR_NEW_CURRENT_MODEL),
        ([_EARLIER_FINISHED_RUN], True, NoProposalsReason.WAITING_FOR_NEW_CURRENT_MODEL),
        ([_EARLIER_FINISHED_RUN, _CANCELLED_RUN], True, NoProposalsReason.RUN_CANCELLED),
        (
            [_CANCELLED_RUN, _run(InferenceRunState.RUNNING, in_use=False)],
            True,
            NoProposalsReason.RUN_CANCELLED,
        ),
        ([_CANCELLED_RUN, _run(InferenceRunState.FINISHED)], True, None),
        ([_run(InferenceRunState.FINISHED), _CANCELLED_RUN], True, None),
        (
            [_run(InferenceRunState.FINISHED, covered=False)],
            True,
            NoProposalsReason.RUN_NOT_FINISHED,
        ),
        ([_CANCELLED_RUN], True, NoProposalsReason.RUN_CANCELLED),
        (
            [_run(InferenceRunState.RUNNING), _CANCELLED_RUN],
            True,
            NoProposalsReason.RUN_NOT_FINISHED,
        ),
        (
            [_CANCELLED_RUN, _run(InferenceRunState.FAILED, StopReason.CRASH_OR_SHUTDOWN)],
            True,
            NoProposalsReason.RUN_NOT_FINISHED,
        ),
        ([_run(InferenceRunState.QUEUED)], True, NoProposalsReason.RUN_NOT_FINISHED),
    ],
    ids=[
        "imported before the automatic run",
        "no run follows an import",
        "only an earlier model finished",
        "the current model was cancelled",
        "an earlier model still runs",
        "a later run finished",
        "an earlier run finished",
        "finished without reading the sequence",
        "cancelled",
        "a run still goes",
        "the last run crashed",
        "queued",
    ],
)
def test_the_runs_over_a_sequence_say_why_it_has_no_proposal(
    runs: list[CoveringRun], *, a_run_follows_an_import: bool, reason: NoProposalsReason | None
) -> None:
    assert why_no_proposals(runs, a_run_follows_an_import=a_run_follows_an_import) is reason
