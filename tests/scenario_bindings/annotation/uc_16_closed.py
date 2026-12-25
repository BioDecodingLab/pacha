"""Steps of UC-16 E7, a review assignment closed and a role removed while her answers wait.

Greta cancels Olga's assignment and then removes her expert role before Olga's two answers reach
the cloud store. The arrival check of Synchronisation and membership keeps them without counting
them, so the steps land them with that verdict. The Desktop shell stands beside the world. It
reads from Annotation's file whose assignment closed, and fake kept acts say what the view of
Synchronisation and membership would say.
"""

import datetime as dt
import re
from typing import TYPE_CHECKING, Final

import pytest

from pacha.annotation.errors import AnswererLostRole
from pacha.shared_kernel.enumerations import NoticeKind, Role
from pacha.shared_kernel.identifiers import AssignmentId, PersonId
from pacha.shared_kernel.records import Record, Verdict, make_record
from pacha.shared_kernel.values import ArrivalKey, KeptActs
from tests.scenario_bindings.annotation.step_tables import TabledSteps
from tests.support.annotation import KEY
from tests.support.bus import stamp_at
from tests.support.notice_audience import FakeKeptActs
from tests.support.scenario_worlds import ShellBeside

if TYPE_CHECKING:
    from tests.scenario_bindings.annotation.uc_16 import ReviewWorld

FLOWS: Final = frozenset({"E7"})
"""The flows whose steps this module performs."""
_REASON: Final = "she reviews another station now"


class ClosedSteps(TabledSteps):  # pylint: disable=too-many-instance-attributes  # One per fact that a later step reads.
    """Performs the steps of E7 over the world of one scenario."""

    FLOWS = FLOWS

    def __init__(self, world: "ReviewWorld") -> None:
        """Keep the scenario's world.

        Args:
            world: The world of the scenario.
        """
        self._world = world
        self._shell: ShellBeside | None = None
        self._kept = FakeKeptActs()
        self._late: list[tuple[Record, ...]] = []
        self._earlier: Record | None = None
        self._greta: PersonId | None = None
        self._assignment: AssignmentId | None = None

    # -- Given and When -------------------------------------------------------------------------

    def _on_the_bus(self) -> None:
        queue = self._world.take_batch(3)
        # Her computer sends its files in order, so the records of her take arrive before her
        # answers (D-581). In the other order, a replay finds no assignment for an answer.
        world = self._world.world
        world.arrive(*(record for written in world.outbox.appended for record in written))
        stack, folder = self._world.stack, self._world.folder
        assert stack is not None, "the world opens with a folder and a stack"
        assert folder is not None
        self._shell = stack.enter_context(
            ShellBeside.beside(self._world.world, folder / "shell", kept=self._kept)
        )
        self._greta = queue.scene.another_expert(Role.COORDINATOR)
        self._assignment = queue.scene.assignment

    def _answer(self, place: int) -> tuple[Record, ...]:
        scene, world = self._world.queue_now.scene, self._world.world
        world.service.record_answer(scene.expert, scene.fields[place], scene.value_answer())
        return tuple(world.outbox.appended[-1])

    def _two_wait(self) -> None:
        self._late = [self._answer(0), self._answer(1)]

    def _one_arrived(self) -> None:
        records = self._answer(2)
        self._world.world.arrive(*records)
        (self._earlier,) = [each for each in records if each.type == "Answer"]

    def _greta_closes(self) -> None:
        world, scene = self._world.world, self._world.queue_now.scene
        assert self._shell is not None
        assert self._greta is not None
        assert self._assignment is not None
        self._shell.audience.coordinator_set = frozenset({self._greta})
        world.service.cancel_assignment(self._greta, self._assignment, _REASON, set())
        world.arrive(world.outbox.appended[-1][-1])
        removal = make_record(
            world.clock,
            record_type="RoleGrant",
            version=1,
            author=self._greta,
            key=KEY,
            body={
                "person": str(scene.expert),
                "role": Role.EXPERT.value,
                "valid_from": (world.clock.now() - dt.timedelta(days=30)).isoformat(),
                "removed_at": world.clock.now().isoformat(),
            },
        )
        world.people.give(scene.expert)
        world.people.removals[scene.expert, Role.EXPERT] = ArrivalKey(
            stamp_at(world.minutes + 1), removal.identifier
        )
        world.arrive(removal)

    def _connection_returns(self) -> None:
        answers = [each for records in self._late for each in records if each.type == "Answer"]
        for answer in answers:
            self._kept.kept[answer.identifier] = KeptActs(acts=1, cause="role removed")
        for records in self._late:
            self._world.world.arrive(*records, verdict=Verdict.NOT_COUNTED)

    # -- Then -----------------------------------------------------------------------------------

    def _notices(self, person: PersonId, kind: NoticeKind) -> list[object]:
        assert self._shell is not None
        return [each for each in self._shell.notices_of(person) if each.kind is kind]

    def _told_closed(self) -> bool:
        assert self._shell is not None
        olga = self._world.queue_now.scene.expert
        mine = [
            each
            for each in self._shell.notices_of(olga)
            if each.kind is NoticeKind.ASSIGNMENT_CANCELLED
        ]
        return [(each.assignment, each.text) for each in mine] == [(self._assignment, _REASON)]

    def _told_role(self) -> bool:
        assert self._shell is not None
        notices = self._shell.notices_of(self._world.queue_now.scene.expert)
        closed = [n for n in notices if n.kind is NoticeKind.ASSIGNMENT_CANCELLED]
        removed = [n for n in notices if n.kind is NoticeKind.FOLDER_ACCESS]
        cancelled_at, removed_at = closed[0].raised_at, removed[0].raised_at
        assert cancelled_at is not None
        assert removed_at is not None
        return [n.text for n in removed] == ['{"role":"expert"}'] and cancelled_at < removed_at

    def _kept_not_counted(self) -> bool:
        rows = self._world.world.rows(
            "SELECT counted FROM answer WHERE id IN (?, ?)",
            *(
                str(each.identifier)
                for records in self._late
                for each in records
                if each.type == "Answer"
            ),
        )
        return rows == [(0,), (0,)]

    def _told_why(self) -> bool:
        assert self._greta is not None
        olga = self._world.queue_now.scene.expert
        return bool(self._notices(olga, NoticeKind.RECORD_NOT_COUNTED)) and bool(
            self._notices(self._greta, NoticeKind.RECORDS_KEPT_NOT_COUNTED)
        )

    def _nothing_more(self) -> bool:
        scene, world = self._world.queue_now.scene, self._world.world
        written = len(world.outbox.appended)
        with pytest.raises(AnswererLostRole):
            world.service.record_answer(scene.expert, scene.fields[2], scene.value_answer())
        return len(world.outbox.appended) == written

    def _earlier_count(self) -> bool:
        assert self._earlier is not None
        rows = self._world.world.rows(
            "SELECT counted FROM answer WHERE id = ?", str(self._earlier.identifier)
        )
        return rows == [(1,)]

    # The tables stand after the methods that they name.
    _GIVEN = (
        (re.compile(r"Olga, an expert, is on a bus without signal"), _on_the_bus),
        (
            re.compile(r"Olga answers two fields at 09:50, which wait in her outbox"),
            _two_wait,
        ),
        (
            re.compile(r"Olga's earlier answers reached the cloud store before 10:00"),
            _one_arrived,
        ),
    )
    _WHEN = (
        (
            re.compile(
                r"at 10:00 Greta, a coordinator, cancels Olga's review assignment and then removes"
                r" her expert role"
            ),
            _greta_closes,
        ),
        (re.compile(r"Olga's connection returns at 10:20"), _connection_returns),
    )
    _THEN = (
        (
            re.compile(
                r"PACHA first tells Olga that her review assignment is closed, cancelled by Greta"
            ),
            _told_closed,
        ),
        (
            re.compile(r"PACHA then tells Olga that she no longer holds the expert role"),
            _told_role,
        ),
        (
            re.compile(
                r"Olga's two answers arrive after the change and stay in the history, not counted"
            ),
            _kept_not_counted,
        ),
        (re.compile(r"PACHA tells Olga why, and Greta may count them"), _told_why),
        (re.compile(r"PACHA saves nothing more as Olga's"), _nothing_more),
        (
            re.compile(r"the answers that reached the cloud store before 10:00 still count"),
            _earlier_count,
        ),
    )
