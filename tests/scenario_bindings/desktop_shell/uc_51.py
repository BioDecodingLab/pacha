"""The scenario binding of UC-51, Consult pending work: the notices flow on one invented computer.

Flow V2 runs against the shell's own file: the notices, the read mark and the filter. The flows
that read the pending work of the roles and the matches by name need the views of the modules
that own those items, which no merged task fills yet. Their scenarios report pending with the view
they wait for (D-1038); the task that fills a view writes their steps here.
"""

# pylint: disable=duplicate-code  # Every binding reads its steps in the same shape.

import re
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from dataclasses import dataclass, field
from pathlib import Path
from typing import Final

import pytest

from pacha.desktop_shell import store
from pacha.shared_kernel.dtos import Notice
from pacha.shared_kernel.enumerations import NoticeFilter, NoticeKind
from pacha.shared_kernel.identifiers import NoticeId
from tests.acceptance.steps.scenario import Keyword, Step
from tests.support.desktop_shell import ShellSetup, person_named, shell_in

_LORENA: Final = person_named("Lorena Castillo")
_VALERIA: Final = person_named("Valeria Montes")
_PHOTOS: Final = "the photos of batch EST26-0518-3c9e are on the computer"
_REOPENED: Final = "the count of EST03_R1-0398 was reopened and needs more answers"
_REGISTRY: Final[list[tuple[Keyword, re.Pattern[str], Callable[..., None]]]] = []

# The flows that wait, each with the views that its steps read and no merged task fills.
_WAITING: Final = {
    "main": "PeopleView, PendingWorkView and the views that count the week's work",
    "V1": "a review batch of 62 doubtful fields in the shell's world, which no task arranges yet",
    "V3": "PeopleView and SearchView",
    "E1": "the steps of a computer that works offline, which no binding holds yet",
    "V5": "PeopleView, whose awaiting_role no handler writes yet",
    "V6": (
        "a Field register beside the shell's file, the erasure of the bin after 30 days and "
        "the yearly line in PendingWorkView"
    ),
}


def _step(keyword: Keyword, pattern: str) -> Callable[[Callable[..., None]], Callable[..., None]]:
    """Register a method as the handler of the steps whose text matches the pattern in full."""

    def register(method: Callable[..., None]) -> Callable[..., None]:
        _REGISTRY.append((keyword, re.compile(pattern), method))
        return method

    return register


@dataclass
class ConsultWorkWorld:
    """One computer's shell with the notices of two people.

    Attributes:
        shell: The shell's setup.
        folder: The data folder, which holds the shell's file and nothing else.
        notices: The notices that the Given step listed, by their text.
        shown: The notices that the last When step returned.
    """

    shell: ShellSetup
    folder: Path
    notices: dict[str, NoticeId] = field(default_factory=dict)
    shown: list[Notice] = field(default_factory=list)

    def given(self, step: Step) -> None:
        """Arrange the state that a Given step states."""
        self._run(Keyword.GIVEN, step)

    def when(self, step: Step) -> None:
        """Carry out the act that a When step states."""
        self._run(Keyword.WHEN, step)

    def then(self, step: Step) -> bool:
        """Check what a Then step states; a failed check raises with its reason."""
        self._run(Keyword.THEN, step)
        return True

    def snapshot(self) -> bytes:
        """Digest the shell's file and the fakes."""
        return self.shell.snapshot()

    def _run(self, keyword: Keyword, step: Step) -> None:
        if step.flow in _WAITING:
            pytest.skip(f"pending: UC-51 flow {step.flow} waits for {_WAITING[step.flow]}")
        for registered, pattern, method in _REGISTRY:
            found = pattern.fullmatch(step.text)
            if registered is keyword and found is not None:
                method(self, found)
                return
        message = f"UC-51 flow {step.flow} has no binding for the {keyword} step «{step.text}»"
        raise AssertionError(message)

    @_step(Keyword.GIVEN, r"Lorena Castillo, an annotator, has two unread notices, .*")
    def lorena_has_two_unread_notices(self, found: re.Match[str]) -> None:
        """List her two notices, and a third for a coordinator, who must not see her read mark."""
        del found
        self.notices[_PHOTOS] = self.shell.add_notice(_LORENA, NoticeKind.COMPLETED, _PHOTOS, 1)
        self.notices[_REOPENED] = self.shell.add_notice(
            _LORENA, NoticeKind.FIELD_REOPENED, _REOPENED, 2
        )
        self.shell.add_notice(_VALERIA, NoticeKind.FIELD_REOPENED, _REOPENED, 3)

    @_step(Keyword.WHEN, r"Lorena Castillo shows only the unread notices")
    def lorena_shows_the_unread_notices(self, found: re.Match[str]) -> None:
        """Ask for the unread notices."""
        del found
        self.shown = self.shell.service.list_notices(_LORENA, NoticeFilter.UNREAD)
        assert {notice.text for notice in self.shown} == {_PHOTOS, _REOPENED}

    @_step(
        Keyword.WHEN,
        r"Lorena Castillo marks read the notice about the photos of batch EST26-0518-3c9e",
    )
    def lorena_marks_the_photos_read(self, found: re.Match[str]) -> None:
        """Mark the notice about the photos read."""
        del found
        self.shell.service.mark_notices_read(_LORENA, {self.notices[_PHOTOS]})

    @_step(Keyword.THEN, r"that notice leaves the list and one notice remains unread")
    def the_notice_leaves_the_unread_list(self, found: re.Match[str]) -> None:
        """Read the unread list: only the reopened count remains."""
        del found
        unread = self.shell.service.list_notices(_LORENA, NoticeFilter.UNREAD)
        assert [notice.text for notice in unread] == [_REOPENED]

    @_step(Keyword.WHEN, r"Lorena Castillo shows all notices")
    def lorena_shows_all_notices(self, found: re.Match[str]) -> None:
        """Ask for every notice."""
        del found
        self.shown = self.shell.service.list_notices(_LORENA, NoticeFilter.ALL)

    @_step(Keyword.THEN, r"the notice about the photos appears again, shown as read")
    def the_photos_notice_shows_read(self, found: re.Match[str]) -> None:
        """Read every notice: the photos' one is read, the newest first."""
        del found
        every = self.shell.service.list_notices(_LORENA, NoticeFilter.ALL)
        assert [(notice.text, notice.read) for notice in every] == [
            (_REOPENED, False),
            (_PHOTOS, True),
        ]

    @_step(Keyword.THEN, r"nobody else sees the read mark")
    def nobody_else_sees_the_mark(self, found: re.Match[str]) -> None:
        """Read that the coordinator's notice stays unread and the mark names only Lorena."""
        del found
        hers = store.notices_of(self.shell.own.connection, _VALERIA)
        assert [(notice.text, notice.read) for notice in hers] == [(_REOPENED, False)]
        marks = self.shell.own.connection.execute("SELECT person FROM notice_read").fetchall()
        assert {row[0] for row in marks} == {str(_LORENA)}

    @_step(Keyword.THEN, r"no record file holds the read mark")
    def no_record_file_holds_the_mark(self, found: re.Match[str]) -> None:
        """Read that the mark sits in the shell's own file and that no other file exists."""
        del found
        names = {path.name for path in self.folder.iterdir()}
        assert all(name.startswith("desktop_shell.sqlite3") for name in names), names
        marked = self.shell.own.connection.execute("SELECT count(*) FROM notice_read").fetchone()
        assert marked[0] == 1


@contextmanager
def open_world(folder: Path) -> Iterator[ConsultWorkWorld]:
    """Open the computer's shell in the folder."""
    with shell_in(folder) as shell:
        yield ConsultWorkWorld(shell, folder)
