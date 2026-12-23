"""Work apart waits for each step that it hands to the core's thread, until the core closes.

A fake way back keeps the steps, and the test runs them as the core's thread would (D-1059).
"""

import threading
from collections.abc import Callable
from concurrent.futures import Future

import pytest

from pacha.shared_kernel.work import CoreClosingError, ThreadApart, answer_of

PATIENCE = 30.0


class _WayBack(ThreadApart):
    """Keeps each step until the test runs it, and closes when the test says so."""

    def __init__(self) -> None:
        self.steps: list[Callable[[], None]] = []
        self.arrived = threading.Event()
        self.closing = False

    def hand_back(self, step: Callable[[], None]) -> None:
        self.steps.append(step)
        self.arrived.set()

    def hand_back_conclusion(self, step: Callable[[], None]) -> None:
        self.hand_back(step)

    @property
    def stopping(self) -> bool:
        return self.closing


class _ClosesAfterTheStep(_WayBack):
    """A core that runs the waiting step and closes between two looks of the work."""

    @property
    def stopping(self) -> bool:
        while self.steps:
            self.steps.pop()()
        return True


def _work(back: ThreadApart, step: Callable[[], int]) -> Future[int]:
    """Hand a step over on a thread apart, which never holds the test's own process open."""
    work: Future[int] = Future()

    def run() -> None:
        try:
            work.set_result(answer_of(back, step))
        # pylint: disable-next=broad-exception-caught  # The test reads every failure.
        except Exception as failure:  # noqa: BLE001  # The test reads every failure.
            work.set_exception(failure)

    threading.Thread(target=run, daemon=True).start()
    return work


def test_the_work_waits_for_the_answer_that_the_cores_thread_gives() -> None:
    back = _WayBack()
    ran_on: list[str] = []

    def step() -> int:
        ran_on.append(threading.current_thread().name)
        return 7

    work = _work(back, step)
    assert back.arrived.wait(PATIENCE)
    waited = not work.done()
    back.steps.pop()()

    assert (waited, work.result(PATIENCE)) == (True, 7)
    assert ran_on == [threading.current_thread().name]


def test_a_failed_step_fails_the_work_and_spares_the_cores_thread() -> None:
    back = _WayBack()

    def step() -> int:
        message = "the module's file refused the row"
        raise OSError(message)

    work = _work(back, step)
    assert back.arrived.wait(PATIENCE)
    back.steps.pop()()

    with pytest.raises(OSError, match="refused the row"):
        work.result(PATIENCE)


def test_a_core_that_closes_first_ends_the_wait() -> None:
    back = _WayBack()
    back.closing = True

    with pytest.raises(CoreClosingError):
        _work(back, lambda: 7).result(PATIENCE)


def test_a_step_that_ran_right_before_the_closing_still_gives_its_answer() -> None:
    # The photo of that step lies in the local store, so the work must not report it as dropped.
    assert _work(_ClosesAfterTheStep(), lambda: 7).result(PATIENCE) == 7
