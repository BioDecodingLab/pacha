"""Steps of UC-16 E8, a review assignment replaced and an escalated field's limit passing.

Greta replaces Olga with Hanna after 20 answers, Hanna escalates the guan's species, the 22nd
field of the batch, and PACHA hands the escalation back when Freya's limit passes. The Desktop
shell stands beside the world, and its fake audience says what Annotation's view would say. The
last step removes the clip from Freya's computer, which waits for Media.
"""

import datetime as dt
import re
from typing import TYPE_CHECKING, Final

import pytest

from pacha.annotation.errors import AssignmentNoLongerOpen
from pacha.desktop_shell.audience import ClosedAssignment
from pacha.shared_kernel.dtos import Doubt, Notice
from pacha.shared_kernel.enumerations import NoticeKind, Role
from pacha.shared_kernel.files import Module
from pacha.shared_kernel.identifiers import AssignmentId, FieldOfASequenceId, PersonId
from pacha.shared_kernel.records import Record
from pacha.shared_kernel.views import AssignmentView, OwnerFile
from tests.acceptance.steps.scenario import PENDING
from tests.scenario_bindings.annotation.assign_flows import MEDIA_WAIT
from tests.scenario_bindings.annotation.step_tables import TabledSteps
from tests.support.answers import START
from tests.support.scenario_worlds import ShellBeside

if TYPE_CHECKING:
    from tests.scenario_bindings.annotation.uc_16 import ReviewWorld

FLOWS: Final = frozenset({"E8"})
"""The flows whose steps this module performs."""
_REASON: Final = "Olga has not answered for two weeks"
_ANSWERED: Final = 20
_LIMIT_DAYS: Final = 5


class ReassignedSteps(TabledSteps):  # pylint: disable=too-many-instance-attributes  # One per fact that a later step reads.
    """Performs the steps of E8 over the world of one scenario."""

    FLOWS = FLOWS

    def __init__(self, world: "ReviewWorld") -> None:
        """Keep the scenario's world.

        Args:
            world: The world of the scenario.
        """
        self._world = world
        self._shell: ShellBeside | None = None
        self._people: dict[str, PersonId] = {}
        self._escalation: AssignmentId | None = None

    # -- Shortcuts ------------------------------------------------------------------------------

    @property
    def _open_field(self) -> FieldOfASequenceId:
        # The 21st field, which Olga has open when the assignment closes.
        return self._world.queue_now.scene.fields[_ANSWERED]

    @property
    def _guan(self) -> FieldOfASequenceId:
        # The field that Hanna escalates, which Olga neither answered nor has open.
        return self._world.queue_now.scene.fields[_ANSWERED + 1]

    def _notices(self, name: str) -> list[Notice]:
        assert self._shell is not None
        return self._shell.notices_of(self._people[name])

    def _land(self, records: tuple[Record, ...]) -> None:
        # A record arrives after the trusted time, so that a time limit reads its stamp as the
        # notaries would set it (D-371).
        world = self._world.world
        world.minutes = max(world.minutes, (world.clock.now() - START) // dt.timedelta(minutes=1))
        world.arrive(*records)

    # -- Given and When -------------------------------------------------------------------------

    def _not_answered(self) -> None:
        queue = self._world.take_batch(_ANSWERED + 2)
        stack, folder = self._world.stack, self._world.folder
        assert stack is not None, "the world opens with a folder and a stack"
        assert folder is not None
        self._shell = stack.enter_context(ShellBeside.beside(self._world.world, folder / "shell"))
        self._people["Olga"] = queue.scene.expert
        self._world.world.clock.advance(dt.timedelta(days=14))

    def _replaced(self) -> None:
        world, scene = self._world.world, self._world.queue_now.scene
        olga = self._people["Olga"]
        for row in scene.fields[:_ANSWERED]:
            world.service.record_answer(olga, row, scene.value_answer())
            self._land(tuple(world.outbox.appended[-1]))
        greta = scene.another_expert(Role.COORDINATOR)
        hanna = self._people["Hanna"] = scene.another_expert(Role.EXPERT)
        world.service.reassign_assignment(greta, scene.assignment, hanna, _REASON, set())
        records = tuple(world.outbox.appended[-1])
        (closing,) = [each for each in records if each.type == "Reassignment"]
        (taken,) = [each for each in records if each.type == "BatchAssignment"]
        assert self._shell is not None
        self._shell.audience.closed[closing.identifier] = ClosedAssignment(
            scene.assignment,
            olga,
            successor=AssignmentId(taken.identifier),
            successor_holder=hanna,
        )
        self._land(records)

    def _escalated(self) -> None:
        world, hanna = self._world.world, self._people["Hanna"]
        freya = self._people["Freya"] = self._world.queue_now.scene.another_expert(Role.SPECIALIST)
        world.time_limits.days[freya] = _LIMIT_DAYS
        world.service.escalate_fields(hanna, {self._guan}, Doubt(reason=None, text=None), freya)
        records = tuple(world.outbox.appended[-1])
        (escalation,) = [each for each in records if each.type == "Escalation"]
        self._escalation = AssignmentId(escalation.identifier)
        assert self._shell is not None
        self._shell.issued_by(self._escalation, hanna)
        self._land(records)

    def _opens_pacha(self) -> None:
        # Her computer holds every record that has arrived, so opening PACHA writes nothing.
        pass

    def _limit_passes(self) -> None:
        world, scene = self._world.world, self._world.queue_now.scene
        world.people.keys[world.key] = scene.another_expert(Role.COORDINATOR)
        world.clock.advance(dt.timedelta(days=_LIMIT_DAYS, seconds=1))
        world.service.hand_back_overdue_assignments(world.clock.now())
        (record,) = world.outbox.appended[-1]
        assert self._shell is not None
        assert self._escalation is not None
        self._shell.audience.closed[record.identifier] = ClosedAssignment(
            self._escalation,
            self._people["Freya"],
            self._people["Hanna"],
            fields=(self._guan,),
        )
        self._land((record,))

    # -- Then -----------------------------------------------------------------------------------

    def _told_reassigned(self) -> bool:
        assignment = self._world.queue_now.scene.assignment
        return [
            (each.assignment, each.text)
            for each in self._notices("Olga")
            if each.kind is NoticeKind.REPLACED
        ] == [(assignment, _REASON)]

    def _answers_count(self) -> bool:
        rows = self._world.world.rows(
            "SELECT counted FROM answer WHERE classified_by = ?", str(self._people["Olga"])
        )
        return rows == [(1,)] * _ANSWERED

    def _saves_nothing_from(self, name: str, row: FieldOfASequenceId) -> bool:
        world, scene = self._world.world, self._world.queue_now.scene
        written = len(world.outbox.appended)
        with pytest.raises(AssignmentNoLongerOpen):
            world.service.record_answer(self._people[name], row, scene.value_answer())
        return len(world.outbox.appended) == written

    def _open_work_is_lost(self) -> bool:
        return self._saves_nothing_from("Olga", self._open_field)

    def _media_leave_olga(self) -> bool:
        # Media reads this view before it keeps a batch's files on a computer (D-1038).
        world, scene = self._world.world, self._world.queue_now.scene
        view = AssignmentView(OwnerFile.of(world.folder, Module.ANNOTATION))
        return not view.is_open(self._people["Olga"], scene.offer.batch)

    def _freya_told(self) -> bool:
        return [
            each.field
            for each in self._notices("Freya")
            if each.kind is NoticeKind.TIME_LIMIT_PASSED
        ] == [self._guan]

    def _no_review_assignment_named(self) -> bool:
        return all(each.assignment is None for each in self._notices("Freya"))

    def _field_saves_nothing_more(self) -> bool:
        return self._saves_nothing_from("Freya", self._guan)

    def _clip_leaves_freya(self) -> bool:
        pytest.skip(
            f"{PENDING} UC-16 flow E8: {MEDIA_WAIT}; the files of an escalated field wait for task"
            " M-ESCALATE (#510)"
        )

    # The tables stand after the methods that they name.
    _GIVEN = (
        (
            re.compile(
                r"Olga, an expert, has not answered in review batch CAM25-0930-e61b for 14 days"
            ),
            _not_answered,
        ),
        (
            re.compile(
                r"Greta, a coordinator, replaces Olga with Hanna and keeps Olga's 20 answers"
            ),
            _replaced,
        ),
        (
            re.compile(
                r"Hanna escalated a guan's species to Freya, a specialist in birds, with a time"
                r" limit of 5 days"
            ),
            _escalated,
        ),
    )
    _WHEN = (
        (re.compile(r"Olga opens PACHA with the 21st field open"), _opens_pacha),
        (
            re.compile(r"the time limit of the guan's species passes while Freya works on it"),
            _limit_passes,
        ),
    )
    _THEN = (
        (
            re.compile(
                r"PACHA tells Olga at once that her review assignment is closed as Reassigned"
            ),
            _told_reassigned,
        ),
        (re.compile(r"Olga's 20 answers count"), _answers_count),
        (re.compile(r"Olga's work on the open field is lost"), _open_work_is_lost),
        (re.compile(r"the batch's photos and clips leave Olga's computer"), _media_leave_olga),
        (
            re.compile(
                r"PACHA tells Freya that the field went back to the review queue because its time"
                r" limit passed"
            ),
            _freya_told,
        ),
        (re.compile(r"PACHA names no review assignment closed"), _no_review_assignment_named),
        (re.compile(r"PACHA saves nothing more of the field"), _field_saves_nothing_more),
        (
            re.compile(r"PACHA removes the field's clip from Freya's computer"),
            _clip_leaves_freya,
        ),
    )
