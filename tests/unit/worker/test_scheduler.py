"""Tests of the order in which the worker runs its jobs (S7 of D-1061)."""

from collections.abc import Iterator
from dataclasses import dataclass, field
from pathlib import Path

import pytest
from hypothesis import given
from hypothesis import strategies as st

from pacha.models.worker_messages import (
    Detected,
    Ended,
    FromWorker,
    JobKind,
    JobOutcome,
    JobSheet,
    RunSettings,
)
from pacha_worker.scheduler import Scheduler, Steps


@dataclass
class _Runner:
    """Gives one message per medium, and remembers which jobs closed before their end."""

    fail_at: int | None = None
    silent: bool = False
    closed: list[str] = field(default_factory=list)

    def __call__(self, sheet: JobSheet) -> Steps:
        try:
            for index, medium in enumerate(sheet.media_paths):
                if index == self.fail_at:
                    problem = f"medium {medium} broke the model"
                    raise ValueError(problem)
                found = Detected(subject=sheet.subject, medium=medium, boxes=())
                yield None if self.silent else found
        except GeneratorExit:
            self.closed.append(sheet.subject)
            raise


def _sheet(kind: JobKind, subject: str, media: int = 2) -> JobSheet:
    paths = [Path(f"{subject}-{index}.jpg") for index in range(media)]
    return JobSheet.create(kind, subject, [Path("w.onnx")], paths, RunSettings(input_size=32))


def _scheduler(runner: _Runner | None = None) -> Scheduler:
    chosen = _Runner() if runner is None else runner
    return Scheduler({JobKind.INFERENCE: chosen, JobKind.RECOMPUTE: chosen, JobKind.TIMING: chosen})


def _subject(message: FromWorker) -> str:
    return message.subject


def _run_out(scheduler: Scheduler) -> Iterator[FromWorker]:
    while scheduler.busy:
        yield from scheduler.step()


def _ended(subject: str, outcome: JobOutcome = JobOutcome.FINISHED) -> Ended:
    return Ended(subject=subject, outcome=outcome)


def test_a_quick_job_runs_ahead_of_a_long_run_that_waits() -> None:
    scheduler = _scheduler()
    scheduler.order(_sheet(JobKind.INFERENCE, "long"))
    scheduler.order(_sheet(JobKind.RECOMPUTE, "quick"))

    messages = list(_run_out(scheduler))

    assert [(_subject(m), type(m).__name__) for m in messages] == [
        ("quick", "Detected"),
        ("quick", "Detected"),
        ("quick", "Ended"),
        ("long", "Detected"),
        ("long", "Detected"),
        ("long", "Ended"),
    ]


def test_a_long_run_keeps_its_place_and_resumes_at_its_next_medium() -> None:
    scheduler = _scheduler()
    scheduler.order(_sheet(JobKind.INFERENCE, "long", media=3))
    first = scheduler.step()
    scheduler.order(_sheet(JobKind.TIMING, "quick", media=1))
    scheduler.order(_sheet(JobKind.INFERENCE, "later", media=1))

    messages = [*first, *_run_out(scheduler)]

    media = [str(m.medium) for m in messages if isinstance(m, Detected)]
    assert media == ["long-0.jpg", "quick-0.jpg", "long-1.jpg", "long-2.jpg", "later-0.jpg"]


def test_long_runs_end_in_the_order_they_arrived() -> None:
    scheduler = _scheduler()
    for subject in ("first", "second", "third"):
        scheduler.order(_sheet(JobKind.INFERENCE, subject, media=1))

    ends = [m.subject for m in _run_out(scheduler) if isinstance(m, Ended)]

    assert ends == ["first", "second", "third"]


@pytest.mark.parametrize(
    ("first", "second"),
    [
        (JobKind.INFERENCE, JobKind.RECOMPUTE),
        (JobKind.RECOMPUTE, JobKind.RECOMPUTE),
        (JobKind.TIMING, JobKind.INFERENCE),
    ],
    ids=["long then quick", "quick then quick", "quick then long"],
)
def test_a_second_sheet_of_a_subject_that_waits_is_refused_and_the_first_job_runs(
    first: JobKind, second: JobKind
) -> None:
    scheduler = _scheduler()
    scheduler.order(_sheet(first, "run-1"))

    refused = scheduler.order(_sheet(second, "run-1"))

    assert refused == [
        Ended(
            subject="run-1",
            outcome=JobOutcome.REFUSED,
            reason="a job for run-1 already waits or runs",
        )
    ]
    ends = [message for message in _run_out(scheduler) if isinstance(message, Ended)]
    assert ends == [_ended("run-1")]


def test_a_kind_without_a_runner_is_refused_with_its_kind() -> None:
    scheduler = _scheduler()

    refused = scheduler.order(_sheet(JobKind.TRAINING, "run-1"))

    assert refused == [
        Ended(
            subject="run-1",
            outcome=JobOutcome.REFUSED,
            reason="this worker runs no job of kind Training",
        )
    ]
    assert not scheduler.busy


def test_a_stopped_job_that_waits_never_runs() -> None:
    scheduler = _scheduler()
    scheduler.order(_sheet(JobKind.INFERENCE, "first", media=1))
    scheduler.order(_sheet(JobKind.INFERENCE, "second", media=1))

    stopped = scheduler.stop("second")

    assert stopped == [_ended("second", JobOutcome.STOPPED)]
    assert [m.subject for m in _run_out(scheduler)] == ["first", "first"]


def test_a_stopped_job_that_runs_closes_its_steps_and_frees_its_place() -> None:
    runner = _Runner()
    scheduler = _scheduler(runner)
    scheduler.order(_sheet(JobKind.INFERENCE, "long", media=3))
    scheduler.step()

    stopped = scheduler.stop("long")

    assert stopped == [_ended("long", JobOutcome.STOPPED)]
    assert runner.closed == ["long"]
    assert not scheduler.busy


def test_a_stop_for_a_job_that_already_ended_gives_nothing() -> None:
    scheduler = _scheduler()
    scheduler.order(_sheet(JobKind.RECOMPUTE, "quick", media=0))
    list(_run_out(scheduler))

    assert not scheduler.stop("quick")


def test_a_failing_job_ends_with_its_reason_and_the_next_job_runs() -> None:
    scheduler = _scheduler(_Runner(fail_at=1))
    scheduler.order(_sheet(JobKind.INFERENCE, "broken"))
    scheduler.order(_sheet(JobKind.INFERENCE, "next", media=1))

    ends = [m for m in _run_out(scheduler) if isinstance(m, Ended)]

    assert ends == [
        Ended(
            subject="broken",
            outcome=JobOutcome.FAILED,
            reason="ValueError: medium broken-1.jpg broke the model",
        ),
        _ended("next"),
    ]


def test_a_step_without_a_message_gives_nothing_to_send() -> None:
    scheduler = _scheduler(_Runner(silent=True))
    scheduler.order(_sheet(JobKind.TIMING, "timing", media=1))

    assert not scheduler.step()
    assert scheduler.step() == [_ended("timing")]


def test_a_step_without_jobs_gives_nothing() -> None:
    assert not _scheduler().step()


def test_closing_stops_every_job_without_a_message() -> None:
    runner = _Runner()
    scheduler = _scheduler(runner)
    scheduler.order(_sheet(JobKind.INFERENCE, "long"))
    scheduler.order(_sheet(JobKind.RECOMPUTE, "quick"))
    scheduler.step()

    scheduler.close()

    assert not scheduler.busy
    assert runner.closed == ["quick"]


_ACTIONS = st.lists(
    st.one_of(
        st.tuples(st.just("order"), st.sampled_from([JobKind.INFERENCE, JobKind.RECOMPUTE])),
        st.tuples(st.just("step"), st.none()),
    ),
    max_size=30,
)


@given(actions=_ACTIONS, media=st.lists(st.integers(0, 3), min_size=30, max_size=30))
def test_no_long_run_steps_while_a_quick_job_waits_and_every_job_ends_once(
    actions: list[tuple[str, JobKind | None]],
    media: list[int],
) -> None:
    scheduler = _scheduler()
    quick_waiting: set[str] = set()
    long_order: list[str] = []
    messages: list[FromWorker] = []
    for number, (action, kind) in enumerate(actions):
        if action == "order" and kind is not None:
            subject = f"job-{number}"
            scheduler.order(_sheet(kind, subject, media[number]))
            if kind.quick:
                quick_waiting.add(subject)
            else:
                long_order.append(subject)
            continue
        for message in scheduler.step():
            assert message.subject in quick_waiting or not quick_waiting
            if isinstance(message, Ended):
                quick_waiting.discard(message.subject)
            messages.append(message)
    for message in _run_out(scheduler):
        assert message.subject in quick_waiting or not quick_waiting
        if isinstance(message, Ended):
            quick_waiting.discard(message.subject)
        messages.append(message)

    ends = [m.subject for m in messages if isinstance(m, Ended)]
    ordered = [f"job-{n}" for n, (action, _) in enumerate(actions) if action == "order"]
    assert sorted(ends) == sorted(ordered)
    assert [subject for subject in ends if subject in long_order] == long_order
