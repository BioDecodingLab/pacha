"""When each run that holds or waits for this computer's hardware should end.

The rule reads no file and no clock of its own, so the report of one moment is the same whoever
asks (UC-33 main.4, UC-40 main.2). The line of runs gives the standings in its order, and the
adapter of the running core gives the reports of the shell and the measured speeds (D-1114,
reopenable).
"""

import datetime as dt
from collections.abc import Callable, Sequence
from dataclasses import dataclass

from pacha.shared_kernel.identifiers import InferenceRunId, ModelId, TaskId
from pacha.shared_kernel.work import Progress


@dataclass(frozen=True, slots=True)
class LineStanding:
    """Where one run of the line stands.

    Attributes:
        run: The run.
        detector: The detector that the worker runs.
        media: The media that the run reads.
        done: The media that the worker finished.
        task: The run's task in the list of background work, or None until the list shows it.
        works: Whether the worker has the run's sheet, so the run waits for no other.
        quick: Whether the run is a quick request, which holds up no long run (S7 of D-1061).
    """

    run: InferenceRunId
    detector: ModelId
    media: int
    done: int
    task: TaskId | None
    works: bool
    quick: bool


@dataclass(frozen=True, slots=True)
class Forecast:
    """What the line tells of one run's future.

    Attributes:
        estimated_end: When the run should end, or None while no speed is known.
        queued_behind: The run that this one waits behind, or None for a run at work.
    """

    estimated_end: dt.datetime | None
    queued_behind: InferenceRunId | None


def forecasts(
    standings: Sequence[LineStanding],
    *,
    report_of: Callable[[TaskId], tuple[Progress, dt.datetime] | None],
    speed_of: Callable[[ModelId], float | None],
    now: dt.datetime,
) -> dict[InferenceRunId, Forecast]:
    """Give the estimated end of each run of the line.

    A run that reported ends at the time of its last report plus the time left at its speed so
    far. A run that has not reported, or waits, takes its remaining media at the speed that this
    computer measured for its detector, after the long runs ahead of it. An unknown speed leaves
    that run and every run behind it without an end.

    Args:
        standings: The runs, those at work first and then the waiting ones in their order.
        report_of: The last progress report of a task and its time, or None.
        speed_of: The minutes that 1,000 media take with a model here, or None.
        now: The trusted time.

    Returns:
        The forecast of each run.
    """
    found: dict[InferenceRunId, Forecast] = {}
    free_at: dt.datetime | None = now
    ahead: InferenceRunId | None = None
    for standing in standings:
        end = _from_report(standing, report_of) if standing.works else None
        if end is None:
            start = now if standing.works else free_at
            end = _from_speed(standing, start, speed_of)
        found[standing.run] = Forecast(end, None if standing.works else ahead)
        if not standing.quick:
            # A report that is late never lets the next run start in the past.
            free_at = None if end is None else max(end, now)
            ahead = standing.run
    return found


def _from_report(
    standing: LineStanding,
    report_of: Callable[[TaskId], tuple[Progress, dt.datetime] | None],
) -> dt.datetime | None:
    """Give the end at the speed so far, or None before the first finished medium."""
    report = None if standing.task is None else report_of(standing.task)
    if report is None:
        return None
    progress, reported_at = report
    if not progress.units_done:
        return None
    total = standing.media if progress.units_total is None else progress.units_total
    return reported_at + progress.elapsed * (total - progress.units_done) / progress.units_done


def _from_speed(
    standing: LineStanding,
    start: dt.datetime | None,
    speed_of: Callable[[ModelId], float | None],
) -> dt.datetime | None:
    """Give the end at the measured speed of the detector, or None when either is unknown."""
    speed = speed_of(standing.detector)
    if speed is None or start is None:
        return None
    return start + dt.timedelta(minutes=speed * (standing.media - standing.done) / 1000)
