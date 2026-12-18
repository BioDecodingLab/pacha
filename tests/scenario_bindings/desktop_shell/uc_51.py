"""The scenario binding of UC-51, Consult pending work: the notices flow on one invented computer.

Flow V2 runs against the shell's own file: the notices, the read mark and the filter. Flow V4 also
opens Annotation's file beside it, since the shell tells a person that nothing awaits her and
Annotation tells her which batch to take (D-414). The flows that read the pending work of the roles
and the matches by name need the views of the modules that own those items, which no merged task
fills yet. Their scenarios report pending with the view they wait for (D-1038); the task that fills
a view writes their steps here.
"""

# pylint: disable=duplicate-code  # Every binding reads its steps in the same shape.

import re
from collections.abc import Callable, Iterator
from contextlib import ExitStack, contextmanager
from dataclasses import dataclass, field
from pathlib import Path
from typing import Final

import pytest

from pacha.annotation.service import Annotation
from pacha.desktop_shell import store
from pacha.shared_kernel.dtos import Notice, PendingWork
from pacha.shared_kernel.enumerations import NoticeFilter, NoticeKind, Role
from pacha.shared_kernel.identifiers import BatchId, NoticeId, PersonId
from tests.acceptance.steps.scenario import Keyword, Step
from tests.support.annotation import PartitionWorld
from tests.support.annotation_founding import founding_record
from tests.support.desktop_shell import FakePeople, ShellSetup, person_named, shell_in
from tests.support.offer_scene import OfferScene
from tests.support.take import Scene

_LORENA: Final = person_named("Lorena Castillo")
_VALERIA: Final = person_named("Valeria Montes")
_PHOTOS: Final = "the photos of batch EST26-0518-3c9e are on the computer"
_REOPENED: Final = "the count of EST03_R1-0398 was reopened and needs more answers"
_NOTHING: Final = PendingWork(roles=(), week_figures=(), recent_activity=(), notices=())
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
class ConsultWorkWorld:  # pylint: disable=too-many-instance-attributes  # One scene of the flows.
    """One computer's shell with the notices of two people.

    Attributes:
        shell: The shell's setup.
        folder: The data folder, which holds the shell's file and nothing else.
        notices: The notices that the Given step listed, by their text.
        shown: The notices that the last When step returned.
        pending: The pending work that the last When step of V4 read.
        stack: Closes the files that a flow opens beside the shell's.
        annotation: Annotation's scene, once a Given step of V4 opened it.
        offered: The batches on offer in V4, by the code that the scenario gives them.
        alicia: The annotator of V4.
    """

    shell: ShellSetup
    folder: Path
    notices: dict[str, NoticeId] = field(default_factory=dict)
    shown: list[Notice] = field(default_factory=list)
    pending: PendingWork = _NOTHING
    stack: ExitStack = field(default_factory=ExitStack)
    annotation: Scene | None = None
    offered: dict[str, BatchId] = field(default_factory=dict)
    alicia: PersonId | None = None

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

    @property
    def _annotation_service(self) -> Annotation:
        assert self.annotation is not None
        return self.annotation.world.service

    @_step(Keyword.GIVEN, r"Alicia, an annotator, holds no batch and has no unread notice")
    def alicia_holds_nothing(self, found: re.Match[str]) -> None:
        """Make Alicia an annotator in the shell's world and in Annotation's."""
        del found
        world = self.stack.enter_context(PartitionWorld.open(self.folder / "annotation"))
        world.arrive(founding_record(world.clock))
        self.annotation = Scene(world)
        self.alicia = self.annotation.person("Alicia", Role.ANNOTATOR)
        self.shell.views.people = FakePeople({Role.ANNOTATOR})

    @_step(Keyword.GIVEN, r"12 batches are on offer, and the experts gave batch .* the highest .*")
    def twelve_batches_on_offer(self, found: re.Match[str]) -> None:
        """Cut 12 batches on offer, and give the one that the scenario names priority 1."""
        del found
        assert self.annotation is not None
        offers = OfferScene(self.annotation)
        batches = [offers.batch(sequences=1).batch for _ in range(12)]
        self.offered["EST26-0625-a71f"] = batches[7]
        with self.annotation.world.own.transaction() as connection:
            for place, batch in enumerate(batches):
                connection.execute(
                    "UPDATE annotation_batch SET priority = ? WHERE id = ?",
                    (1 if batch == batches[7] else place + 2, str(batch)),
                )

    @_step(Keyword.WHEN, r"Alicia opens PACHA")
    def alicia_opens_pacha(self, found: re.Match[str]) -> None:
        """Ask the shell for the work that awaits her."""
        del found
        assert self.alicia is not None
        self.pending = self.shell.service.get_pending_work(self.alicia)

    @_step(
        Keyword.THEN, r"PACHA says that nothing awaits Alicia and that Alicia may take a batch, .*"
    )
    def nothing_awaits_her(self, found: re.Match[str]) -> None:
        """Read that the shell lists nothing and that 12 batches wait on offer."""
        del found
        assert self.alicia is not None
        assert self.pending.notices == ()
        assert all(not role.items for role in self.pending.roles)
        assert (
            self._annotation_service.get_what_to_start(self.alicia).batches_on_offer == 12
        )  # The scenario's figure.

    @_step(Keyword.THEN, r"PACHA recommends EST26-0625-a71f because .*")
    def the_batch_with_the_highest_priority(self, found: re.Match[str]) -> None:
        """Read that the batch with the highest priority is the one recommended."""
        del found
        assert self.alicia is not None
        start = self._annotation_service.get_what_to_start(self.alicia)
        assert start.recommended == self.offered["EST26-0625-a71f"]


@contextmanager
def open_world(folder: Path) -> Iterator[ConsultWorkWorld]:
    """Open the computer's shell in the folder; a flow that needs Annotation opens its file too."""
    with shell_in(folder) as shell, ExitStack() as stack:
        yield ConsultWorkWorld(shell, folder, stack=stack)
