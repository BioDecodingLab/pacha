"""The scenario binding of UC-51, Consult pending work: the notices flow on one invented computer.

Flow V2 runs against the shell's own file: the notices, the read mark and the filter. Flow V4 also
opens Annotation's file beside it, since the shell tells a person that nothing awaits her and
Annotation tells her which batch to take (D-414). Flow V1 opens a review batch of Annotation, where
Review sequence starts, and flow E1 opens Synchronisation's file, which tells when the computer
last synchronised. In V4 and E1 a fake view gives the pending items, since what they check does not
depend on the kinds. Flow V5 opens the computers of a coordinator and of a member without a role,
and reads each home from the real files of its computer. Flow V6 opens the Field register beside
the shell's file, in uc_51_register.py. The flows that read the remaining items and the matches by
name report pending with the task they wait for (D-1038); the task that fills a view writes their
steps here.
"""

# pylint: disable=duplicate-code  # Every binding reads its steps in the same shape.

import datetime as dt
import re
import uuid
from collections.abc import Callable, Iterator
from contextlib import ExitStack, contextmanager
from dataclasses import dataclass, field
from pathlib import Path
from typing import Final

import pytest

from pacha.annotation.service import Annotation
from pacha.desktop_shell import store
from pacha.desktop_shell.service import DesktopShell
from pacha.shared_kernel.dtos import (
    BatchPosition,
    Notice,
    PendingItem,
    PendingWork,
    PersonChanges,
    PersonData,
    SequenceUnderReview,
    SynchronisationState,
)
from pacha.shared_kernel.enumerations import NoticeFilter, NoticeKind, PendingItemKind, Role
from pacha.shared_kernel.identifiers import BatchId, NoticeId, PersonId, StorageAccountId
from pacha.synchronisation.exchange_store import ExchangeOutcome
from tests.acceptance.steps.scenario import Keyword, Step
from tests.scenario_bindings.desktop_shell.uc_51_register import RegisterLineFlow
from tests.support.annotation import PartitionWorld
from tests.support.annotation_founding import founding_record
from tests.support.desktop_shell import (
    FakePeople,
    ShellSetup,
    person_named,
    shell_in,
)
from tests.support.exchange_queries import log
from tests.support.founding import (
    DETAILS,
    PLACE,
    SHARED,
    FoundingWorld,
    access,
    founder_id,
    founding_world,
)
from tests.support.module_files import ModuleFiles
from tests.support.offer_scene import OfferScene
from tests.support.people import (
    add_person,
    deliver,
    grant_of,
    joining_world,
    no_changes,
    organisation_of,
    sign_up_request,
)
from tests.support.review_queries import ReviewQueue
from tests.support.take import Scene
from tests.support.waiting_work import READ_BY_THE_HOME

_LORENA: Final = person_named("Lorena Castillo")
_VALERIA: Final = person_named("Valeria Montes")
_PHOTOS: Final = "the photos of batch EST26-0518-3c9e are on the computer"
_REOPENED: Final = "the count of EST03_R1-0398 was reopened and needs more answers"
_NOTHING: Final = PendingWork(roles=(), week_figures=(), recent_activity=(), notices=())
_REGISTRY: Final[list[tuple[Keyword, re.Pattern[str], Callable[..., None]]]] = []

_DOUBTS: Final = 62
"""How many doubtful fields the review batch EST25-0930-rev1 holds."""
_IVAN: Final = "Iván Robles"
_IVANS_ACCOUNT: Final = StorageAccountId("ivan.robles@example.org")
_HUGO: Final = PersonData(
    full_name="Hugo Salinas",
    contact="hugo.salinas@example.org",
    roles=frozenset({Role.COORDINATOR}),
    specialty=frozenset(),
)
"""The coordinator of V5 who shared the organisation's folder."""
_TWO_HOURS: Final = dt.timedelta(hours=2)
_HELD_ITEM: Final = PendingItem(
    kind=PendingItemKind.IDLE_ASSIGNMENT,
    count=2,
    waited_days=19,
    time_limit=None,
    subject="batch EST26-0601-b2d4",
    warning=None,
)
"""A coordinator's item that depends on other people's answers, as E1 warns."""

# The flows that wait, each with the tasks of the board that build what its steps read.
_WAITING: Final = {
    "main": (
        "the pending items of get_pending_work that task #439 builds, and a view that counts the"
        " week's figures and the recent activity, which the design does not name"
    ),
    "V3": "list_matches over the modules' names, which task #437 builds",
}


def _step(keyword: Keyword, pattern: str) -> Callable[[Callable[..., None]], Callable[..., None]]:
    """Register a method as the handler of the steps whose text matches the pattern in full."""

    def register(method: Callable[..., None]) -> Callable[..., None]:
        _REGISTRY.append((keyword, re.compile(pattern), method))
        return method

    return register


@dataclass
class _MemberWithoutRole:
    """The two computers of V5: Valeria's, which founded the organisation, and Iván's.

    Attributes:
        office: The files of membership on Valeria's computer.
        laptop: The files of membership on Iván's computer, which joined the organisation.
        office_home: The shell that Valeria opens.
        laptop_home: The shell that Iván opens.
        valeria: The coordinator, who founded the organisation.
        ivan: The member; set once he signed up.
        before: The digest of Iván's file and the count of his waiting records, taken before he
            opened PACHA.
    """

    office: FoundingWorld
    laptop: FoundingWorld
    office_home: DesktopShell
    laptop_home: DesktopShell
    valeria: PersonId
    ivan: PersonId | None = None
    before: tuple[bytes, int] = (b"", 0)

    @property
    def member(self) -> PersonId:
        """Iván, who has signed up."""
        assert self.ivan is not None
        return self.ivan

    def ivans_work(self) -> PendingWork:
        """Ask the shell of Iván's computer for the work that awaits him."""
        return self.laptop_home.get_pending_work(self.member)

    def valerias_work(self) -> PendingWork:
        """Ask the shell of Valeria's computer for the work that awaits her."""
        return self.office_home.get_pending_work(self.valeria)

    def kept_by_ivan(self) -> tuple[bytes, int]:
        """Digest what Iván's computer keeps and count the records that wait to leave it."""
        return self.laptop.snapshot(), len(self.laptop.outbox.records_for(SHARED))


@dataclass
class ConsultWorkWorld:  # pylint: disable=too-many-instance-attributes,too-many-public-methods  # One scene, and one method for each step.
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
        review: Annotation's file with the review batch of V1, once its Given step made it.
        opened: The doubtful field that V1 opened.
        station: Synchronisation's file of E1, on the computer at the field station.
        valeria: The coordinator of E1 and V5, who founded the organisation on her computer.
        roleless: The computers of V5, once its first Given step opened them.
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
    review: ReviewQueue | None = None
    opened: SequenceUnderReview | None = None
    station: FoundingWorld | None = None
    valeria: PersonId | None = None
    roleless: _MemberWithoutRole | None = None
    register_line: RegisterLineFlow = field(init=False)

    def __post_init__(self) -> None:
        """Give flow V6 its steps, which open the register's file when they need it."""
        self.register_line = RegisterLineFlow(self.folder, self.stack)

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
        """Digest the shell's file, the fakes and the files of flows E1 and V6."""
        station = b"" if self.station is None else self.station.snapshot()
        return self.shell.snapshot() + station + self.register_line.snapshot()

    def _run(self, keyword: Keyword, step: Step) -> None:
        if step.flow == "V6":
            self.register_line.run(keyword, step)
            return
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

    @_step(Keyword.GIVEN, r"the review batch EST25-0930-rev1 of Valeria Montes, .* 62 doubts")
    def valeria_holds_a_review_batch(self, found: re.Match[str]) -> None:
        """Cut her review batch of 62 doubtful fields, one in each sequence."""
        del found
        annotation = self.stack.enter_context(PartitionWorld.open(self.folder / "annotation"))
        self.review = ReviewQueue.take(annotation, doubts=_DOUBTS)

    @_step(
        Keyword.WHEN,
        r"Valeria Montes, as an expert, opens the 62 doubts of review batch EST25-0930-rev1",
    )
    def valeria_opens_the_doubts(self, found: re.Match[str]) -> None:
        """Ask for the first field, as the review screen does when a pending item opens it."""
        del found
        self.opened = self._next_doubt()

    @_step(Keyword.THEN, r"PACHA starts Review sequence \(UC-16\) on that batch")
    def review_starts_on_the_batch(self, found: re.Match[str]) -> None:
        """Read that the field shown is the first of her batch, and that opening it kept it."""
        del found
        assert self.review is not None
        assert self.opened is not None
        assert self.opened.assignment == self.review.scene.assignment
        assert self.opened.position == BatchPosition(position=1, total=_DOUBTS)
        assert self._next_doubt() == self.opened

    def _next_doubt(self) -> SequenceUnderReview | None:
        """Ask Annotation for the next doubtful field of her review batch."""
        assert self.review is not None
        scene = self.review.scene
        return scene.world.service.get_next_doubtful_field(
            scene.expert, scene.assignment, local_media_only=False
        )

    @_step(
        Keyword.GIVEN,
        r"the computer of Valeria Montes, a coordinator, last synchronised two hours ago",
    )
    def the_computer_synchronised(self, found: re.Match[str]) -> None:
        """Log an exchange that completed two hours ago, and give the computer an item to hold."""
        del found
        folder = self.folder / "station"
        folder.mkdir()
        self.station = self.stack.enter_context(founding_world(folder, clock=self.shell.clock))
        self.station.service.found_organisation(access(), PLACE, DETAILS)
        self.valeria = founder_id(self.station)
        ended = self.shell.clock.now() - _TWO_HOURS
        window = (ended - dt.timedelta(minutes=1), ended)
        log(self.station, window, ExchangeOutcome.COMPLETED)
        # The shell read its views when it opened, so the step fills them and replaces none.
        self.shell.views.people.roles = {Role.COORDINATOR}
        self.shell.views.pending_work.items = {Role.COORDINATOR: [_HELD_ITEM]}

    @_step(Keyword.GIVEN, r"the field station has no internet")
    def the_station_is_offline(self, found: re.Match[str]) -> None:
        """Log the exchange that PACHA tried at the field station, which reached no store."""
        del found
        assert self.station is not None
        now = self.shell.clock.now()
        log(self.station, (now, now), ExchangeOutcome.UNREACHABLE)

    @_step(Keyword.WHEN, r"Valeria Montes opens PACHA at the field station")
    def valeria_opens_pacha(self, found: re.Match[str]) -> None:
        """Ask the shell for the work that awaits her."""
        del found
        self.pending = self._valerias_work()

    @_step(Keyword.THEN, r"PACHA shows what the computer holds")
    def what_the_computer_holds(self, found: re.Match[str]) -> None:
        """Read the item that the computer held before it lost the connection."""
        del found
        (coordinator,) = self.pending.roles
        assert coordinator.role is Role.COORDINATOR
        assert coordinator.items == (_HELD_ITEM,)
        assert self._valerias_work() == self.pending

    @_step(Keyword.THEN, r"PACHA says that the computer last synchronised two hours ago")
    def the_last_synchronisation(self, found: re.Match[str]) -> None:
        """Read the exchange that completed, and not the one that reached no store."""
        del found
        last = self._last_synchronisation().last_synchronised_at
        assert self.shell.clock.now() - last == _TWO_HOURS

    @_step(
        Keyword.THEN,
        r"PACHA warns that the figures that depend on other people may be out of date",
    )
    def the_figures_may_be_out_of_date(self, found: re.Match[str]) -> None:
        """Read the warning beside the figures that it speaks of."""
        del found
        assert self._valerias_work().roles[0].items
        assert self._last_synchronisation().figures_may_be_out_of_date

    @_step(
        Keyword.GIVEN,
        r"Hugo Salinas, a coordinator, shared the organisation's folder in Google Drive with .*",
    )
    def hugo_shared_the_folder(self, found: re.Match[str]) -> None:
        """Found the organisation, record Hugo as a coordinator, and share the folder with Iván."""
        del found
        folders = [self.folder / name for name in ("office", "laptop")]
        for folder in folders:
            folder.mkdir()
            files = ModuleFiles(folder)
            for module in READ_BY_THE_HOME:
                files.create(module)
        clock = self.shell.clock
        office = self.stack.enter_context(founding_world(folders[0], clock=clock))
        office.service.found_organisation(access(), PLACE, DETAILS)
        self.valeria = founder_id(office)
        add_person(office, self.valeria, _HUGO)
        # The folder that Hugo shared is the store that Iván's computer reads its records from.
        laptop = self.stack.enter_context(joining_world(folders[1], office))
        office_home, laptop_home = (self.shell.home_over(folder) for folder in folders)
        self.roleless = _MemberWithoutRole(office, laptop, office_home, laptop_home, self.valeria)

    @_step(Keyword.GIVEN, r"Iván Robles signed up and no coordinator has given Iván Robles a role")
    def ivan_signed_up(self, found: re.Match[str]) -> None:
        """Sign Iván up on his own computer, and hand his records to Valeria's."""
        del found
        world = self._without_role
        request = sign_up_request(
            organisation_of(world.laptop), full_name=_IVAN, display_name=_IVAN
        )
        world.laptop.service.sign_up(_IVANS_ACCOUNT, request)
        deliver(world.laptop, world.office)
        ((ivan,),) = world.laptop.own.connection.execute(
            "SELECT id FROM person WHERE display_name = ?", (_IVAN,)
        ).fetchall()
        world.ivan = PersonId(uuid.UUID(ivan))
        world.before = world.kept_by_ivan()

    @_step(Keyword.WHEN, r"Iván Robles opens PACHA")
    def ivan_opens_pacha(self, found: re.Match[str]) -> None:
        """Ask the shell of Iván's computer for the work that awaits him."""
        del found
        self.pending = self._without_role.ivans_work()

    @_step(Keyword.THEN, r"PACHA says that Iván Robles is a member awaiting a role and that .*")
    def ivan_awaits_a_role(self, found: re.Match[str]) -> None:
        """Read that Iván is signed in without a role, which the window words for him."""
        del found
        world = self._without_role
        signed_in = world.laptop.service.get_signed_in_person()
        assert signed_in is not None
        assert (signed_in.person, signed_in.roles) == (world.member, frozenset())
        assert world.ivans_work().roles == ()

    @_step(
        Keyword.THEN,
        r"PACHA shows no batch, no offer, no sequence and no notice of the organisation's work",
    )
    def ivan_sees_no_work(self, found: re.Match[str]) -> None:
        """Read that the whole answer is empty."""
        del found
        assert self._without_role.ivans_work() == self.pending == _NOTHING

    @_step(Keyword.THEN, r"nothing is recorded")
    def nothing_is_recorded(self, found: re.Match[str]) -> None:
        """Compare what Iván's computer keeps and sends with what it held before he opened it."""
        del found
        world = self._without_role
        assert world.kept_by_ivan() == world.before

    @_step(Keyword.WHEN, r"Valeria Montes, a coordinator, opens PACHA on the laptop of Valeria .*")
    def valeria_opens_her_laptop(self, found: re.Match[str]) -> None:
        """Ask the shell of Valeria's computer for the work that awaits her."""
        del found
        self.pending = self._without_role.valerias_work()

    @_step(
        Keyword.THEN,
        r"the pending items of Valeria Montes list Iván Robles among the members awaiting a role",
    )
    def valeria_sees_ivan(self, found: re.Match[str]) -> None:
        """Read the members awaiting a role, among whom Hugo, a coordinator, does not appear."""
        del found
        assert self._without_role.valerias_work() == self.pending
        (coordinator,) = self.pending.roles
        awaiting = [
            item.subject
            for item in coordinator.items
            if item.kind is PendingItemKind.MEMBER_AWAITING_ROLE
        ]
        assert coordinator.role is Role.COORDINATOR
        assert awaiting == [_IVAN]

    @_step(
        Keyword.WHEN,
        r"Valeria Montes gives Iván Robles the ML practitioner role \(UC-36\) and .* PACHA again",
    )
    def valeria_gives_the_role(self, found: re.Match[str]) -> None:
        """Grant the role on Valeria's computer, carry it to Iván's, and ask his shell again."""
        del found
        world = self._without_role
        granted = PersonChanges.model_validate(
            {**no_changes(), "roles_to_grant": (grant_of(Role.ML_PRACTITIONER),)}
        )
        world.office.service.update_person(world.valeria, world.member, granted)
        deliver(world.office, world.laptop)
        self.pending = world.ivans_work()

    @_step(Keyword.THEN, r"PACHA shows Iván Robles the ML practitioner's items")
    def ivan_sees_the_practitioner_s_items(self, found: re.Match[str]) -> None:
        """Read that his home now answers for that role, and that Valeria's home lets him go.

        The role's items come from Models and datasets, whose reads task #439 builds, so an
        organisation without a run gives none.
        """
        del found
        world = self._without_role
        assert world.ivans_work() == self.pending
        assert [work.role for work in self.pending.roles] == [Role.ML_PRACTITIONER]
        (coordinator,) = world.valerias_work().roles
        kinds = {item.kind for item in coordinator.items}
        assert PendingItemKind.MEMBER_AWAITING_ROLE not in kinds

    @property
    def _without_role(self) -> _MemberWithoutRole:
        assert self.roleless is not None
        return self.roleless

    def _valerias_work(self) -> PendingWork:
        """Ask the shell for the work that awaits Valeria."""
        assert self.valeria is not None
        return self.shell.service.get_pending_work(self.valeria)

    def _last_synchronisation(self) -> SynchronisationState:
        """Ask Synchronisation when Valeria's computer last synchronised."""
        assert self.station is not None
        assert self.valeria is not None
        return self.station.service.get_last_synchronisation(self.valeria)


@contextmanager
def open_world(folder: Path) -> Iterator[ConsultWorkWorld]:
    """Open the computer's shell in the folder; a flow that needs Annotation opens its file too."""
    with shell_in(folder) as shell, ExitStack() as stack:
        yield ConsultWorkWorld(shell, folder, stack=stack)
