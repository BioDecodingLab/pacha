"""When each run of the line should end (UC-33 main.4, UC-40 main.2, D-1114)."""

import datetime as dt
import uuid

from pacha.models.run_estimates import Forecast, LineStanding, forecasts
from pacha.shared_kernel.identifiers import InferenceRunId, ModelId, TaskId
from pacha.shared_kernel.work import Progress

_NOW = dt.datetime(2026, 3, 2, 9, 0, tzinfo=dt.UTC)
_DETECTOR = ModelId(uuid.UUID(int=1))
_OTHER = ModelId(uuid.UUID(int=2))
# 1,000 media take 100 minutes with the detector, so one medium takes 6 seconds.
_SPEEDS = {_DETECTOR: 100.0}


def _standing(  # noqa: PLR0913  # pylint: disable=too-many-arguments  # A test changes any field.
    number: int,
    *,
    media: int = 100,
    done: int = 0,
    works: bool = False,
    quick: bool = False,
    detector: ModelId = _DETECTOR,
) -> LineStanding:
    return LineStanding(
        run=InferenceRunId(uuid.UUID(int=number)),
        detector=detector,
        media=media,
        done=done,
        task=TaskId(uuid.UUID(int=number)),
        works=works,
        quick=quick,
    )


def _forecasts(
    *standings: LineStanding, report: tuple[Progress, dt.datetime] | None = None
) -> list[Forecast]:
    found = forecasts(
        standings,
        report_of=lambda _task: report,
        speed_of=_SPEEDS.get,
        now=_NOW,
    )
    return [found[standing.run] for standing in standings]


def test_a_run_that_reported_ends_at_its_last_report_plus_the_time_left_at_its_speed() -> None:
    reported = _NOW - dt.timedelta(minutes=1)
    # 25 media in 5 minutes, so the 75 media left take 15 minutes.
    report = (Progress(25, 100, dt.timedelta(minutes=5)), reported)

    (run,) = _forecasts(_standing(1, works=True, done=25), report=report)

    assert run == Forecast(reported + dt.timedelta(minutes=15), None)


def test_a_run_that_has_not_reported_takes_its_media_at_the_measured_speed() -> None:
    unreported = (Progress(0, 100, dt.timedelta()), _NOW)

    (run,) = _forecasts(_standing(1, works=True), report=unreported)

    assert run.estimated_end == _NOW + dt.timedelta(minutes=10)


def test_a_run_at_work_without_a_report_takes_only_the_media_left_at_the_measured_speed() -> None:
    (run,) = _forecasts(_standing(1, works=True, media=100, done=40))

    assert run.estimated_end == _NOW + dt.timedelta(minutes=6)


def test_a_waiting_run_follows_the_long_runs_ahead_and_names_the_one_before_it() -> None:
    first, second, third = _forecasts(
        _standing(1, works=True),
        _standing(2, media=50),
        _standing(3, media=10),
    )

    assert second == Forecast(_NOW + dt.timedelta(minutes=15), InferenceRunId(uuid.UUID(int=1)))
    assert third == Forecast(_NOW + dt.timedelta(minutes=16), InferenceRunId(uuid.UUID(int=2)))
    assert first.queued_behind is None


def test_a_quick_request_holds_up_no_long_run() -> None:
    _, waiting = _forecasts(_standing(1, works=True, quick=True), _standing(2, media=50))

    assert waiting == Forecast(_NOW + dt.timedelta(minutes=5), None)


def test_a_quick_request_at_work_beside_a_long_run_waits_for_no_run() -> None:
    _, quick = _forecasts(_standing(1, works=True), _standing(2, media=10, works=True, quick=True))

    assert quick == Forecast(_NOW + dt.timedelta(minutes=1), None)


def test_a_run_whose_end_is_past_never_starts_the_next_run_before_now() -> None:
    long_ago = _NOW - dt.timedelta(hours=1)
    report = (Progress(99, 100, dt.timedelta(minutes=9, seconds=54)), long_ago)

    _, waiting = _forecasts(
        _standing(1, works=True, done=99), _standing(2, media=10), report=report
    )

    assert waiting.estimated_end == _NOW + dt.timedelta(minutes=1)


def test_a_detector_without_a_speed_leaves_its_run_and_every_run_behind_without_an_end() -> None:
    _, unknown, behind = _forecasts(
        _standing(1, works=True),
        _standing(2, detector=_OTHER),
        _standing(3),
    )

    assert (unknown.estimated_end, behind.estimated_end) == (None, None)
    assert behind.queued_behind == InferenceRunId(uuid.UUID(int=2))
