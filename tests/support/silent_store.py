"""Cloud stores that keep each question of an exchange waiting until the test lets them answer.

A store that an outage silences holds rclone for minutes. These doubles hold the question on an
event instead, so a test sees what PACHA does meanwhile and waits for no clock (D-1119).
"""

import threading
from collections.abc import Iterator
from contextlib import contextmanager
from typing import Final

from pacha.synchronisation.asked_ahead import StoreQuestion
from pacha.synchronisation.shared_folder_watch import WatchedFolder
from tests.support.clock import FakeClock
from tests.support.founded_core import ThreadNotingStore
from tests.support.synchronisation import FakeCloudStore

PATIENCE_SECONDS: Final = 30.0
"""How long a test waits for what never comes, before it fails. PACHA's own limit is longer, so a
test whose limit was not shortened sees the store answer first."""
_QUESTION_THREAD: Final = "pacha-store-question"


def wait_for_questions_to_end() -> None:
    """Wait until no thread asks a store any more, once the test has let the store answer."""
    for thread in threading.enumerate():
        if thread.name == _QUESTION_THREAD:
            thread.join(PATIENCE_SECONDS)


class HeldStore(FakeCloudStore):
    """A store that says nothing at all until the test lets it, for a test without a core.

    Attributes:
        asked: Set once a question waits for the store.
        speaks: The test sets it to let the store answer.
    """

    def __init__(self) -> None:
        """Start with a silent store."""
        super().__init__()
        self.asked = threading.Event()
        self.speaks = threading.Event()

    def list_folders(self, folder: str) -> list[str]:
        """List the folders inside a folder, once the store speaks.

        Args:
            folder: The folder.

        Returns:
            Their names.
        """
        self.asked.set()
        self.speaks.wait(PATIENCE_SECONDS)
        return super().list_folders(folder)


def question_to(store: FakeCloudStore) -> StoreQuestion:
    """Ask a store for an invented shared folder, and a clock that answers at once for the time.

    Args:
        store: The store.

    Returns:
        The question, which a thread apart asks.
    """
    return StoreQuestion(WatchedFolder("shared", None), store, FakeClock())


class _Gate:
    """A place in the store where the calls of one kind wait while the test keeps it shut."""

    def __init__(self) -> None:
        self._came = threading.Event()
        self._opened = threading.Event()
        self._opened.set()

    def shut(self) -> None:
        self._came.clear()
        self._opened.clear()

    def open(self) -> None:
        self._opened.set()

    def pass_through(self) -> None:
        self._came.set()
        self._opened.wait(PATIENCE_SECONDS)

    def wait_for_call(self) -> bool:
        return self._came.wait(PATIENCE_SECONDS)


class SilentStore(ThreadNotingStore):
    """A store in memory that the test can silence before a question and let answer later.

    Attributes:
        answered: How many questions the store answered or refused.
        questions: How many times an exchange asked for the shared folder on a thread apart.
        calls: How many times PACHA called the store, its questions included.
        listing_refused: What the store raises at a question; None lets it list the folder.
    """

    def __init__(self) -> None:
        """Start with a store that answers at once."""
        super().__init__()
        self.answered = 0
        self.questions = 0
        self.calls = 0
        self.listing_refused: Exception | None = None
        self._question_gate = _Gate()
        self._exchange_gate = _Gate()

    def fall_silent(self) -> None:
        """Keep each question from here on waiting, and count from zero."""
        self._question_gate.shut()
        self.answered = self.questions = self.calls = 0

    def speak(self) -> None:
        """Let the waiting question have its answer, and wait until that question has ended."""
        self._question_gate.open()
        wait_for_questions_to_end()

    @contextmanager
    def held_exchange(self) -> Iterator[None]:
        """Let the store speak, and hold the exchange that follows until the end of the block.

        The exchange stands at its first call to the store, so it holds the core's thread, and a
        call of the window that comes inside the block waits in line behind it.
        """
        self._exchange_gate.shut()
        try:
            self.speak()
            assert self._exchange_gate.wait_for_call(), "no exchange called the store"
            yield
        finally:
            self._exchange_gate.open()

    def wait_for_question(self) -> None:
        """Wait until an exchange has asked the silent store."""
        assert self._question_gate.wait_for_call(), "no exchange asked the store"

    def list_folders(self, folder: str) -> list[str]:
        """List the folders inside a folder, once the store speaks.

        Args:
            folder: The folder.

        Returns:
            Their names.
        """
        # An exchange that runs also lists folders, on the core's thread, and it asks nothing.
        if threading.current_thread().name != _QUESTION_THREAD:
            return super().list_folders(folder)
        self.questions += 1
        self._question_gate.pass_through()
        self.answered += 1
        if self.listing_refused is not None:
            self.calls += 1
            raise self.listing_refused
        return super().list_folders(folder)

    def _answer(self) -> None:
        self.calls += 1
        if threading.current_thread().name != _QUESTION_THREAD:
            self._exchange_gate.pass_through()
        super()._answer()
