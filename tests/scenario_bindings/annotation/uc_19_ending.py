"""Steps of UC-19 E5 and E10, an escalation that PACHA or a coordinator closes.

The expert escalates a field of her review batch through ``escalate_fields``. PACHA hands the
assignment back when its limit passes, and a coordinator replaces the specialist or cancels the
assignment. The shell's audience is a fake, which each When step tells what Annotation would say,
and the Then steps read the outcome through ``get_escalation_outcome`` and ``list_notices``.
"""

import datetime as dt
import re
from typing import TYPE_CHECKING, ClassVar, Final

from pacha.desktop_shell.audience import ClosedAssignment
from pacha.shared_kernel.dtos import Doubt, EscalatedField
from pacha.shared_kernel.enumerations import HandBackReason, NoticeKind, Role, WaitsFor
from pacha.shared_kernel.identifiers import AssignmentId, FieldOfASequenceId, PersonId
from pacha.shared_kernel.records import Record
from tests.scenario_bindings.annotation.step_tables import Acts, Checks, TabledSteps
from tests.support.answers import START
from tests.support.consensus import queue_as_disagreeing

if TYPE_CHECKING:
    from tests.scenario_bindings.annotation.uc_19 import EscalationWorld

_LIMIT_DAYS: Final = 5


def _text(written: str) -> re.Pattern[str]:
    return re.compile(re.escape(written))


class EndingSteps(TabledSteps):
    """Performs the steps of UC-19 E5 and E10 over the world of the scenario."""

    FLOWS = frozenset({"E5", "E10"})

    def __init__(self, world: "EscalationWorld") -> None:
        """Keep the scenario's world, whose review batch gives the fields to escalate.

        Args:
            world: The world of the scenario.
        """
        self._host = world
        self._field: FieldOfASequenceId | None = None
        self._record: Record | None = None

    # -- Shortcuts ------------------------------------------------------------------------------

    @property
    def _row(self) -> FieldOfASequenceId:
        assert self._field is not None
        return self._field

    @property
    def _old(self) -> AssignmentId:
        return self._host.escalations["Wanda"]

    def _named(self, name: str, *roles: Role) -> PersonId:
        people = self._host.people
        if name not in people:
            people[name] = self._host.scene.another_expert(*roles)
            self._host.world.people.names[people[name]] = name
        return people[name]

    def _escalate(self, field: FieldOfASequenceId) -> None:
        # Henrik is the expert who took the review batch, so he holds each of its fields.
        world, henrik = self._host.world, self._host.scene.expert
        self._host.people["Henrik"] = henrik
        wanda = self._named("Wanda", Role.SPECIALIST)
        world.time_limits.days[wanda] = _LIMIT_DAYS
        # A replacement hands on a field only while it waits in the review queue.
        queue_as_disagreeing(world, (field,))
        world.service.escalate_fields(henrik, {field}, Doubt(reason=None, text=None), wanda)
        records = world.outbox.appended[-1]
        (escalation,) = [each for each in records if each.type == "Escalation"]
        self._field = field
        self._host.escalations["Wanda"] = AssignmentId(escalation.identifier)
        self._host.shell.issued_by(self._host.escalations["Wanda"], henrik)
        world.arrive(*records)

    def _closed(self, record: Record, successor_holder: PersonId | None = None) -> None:
        # The fake audience says what Annotation's view would: whom the record closed, and the
        # escalation that replaced it.
        successor = None if successor_holder is None else AssignmentId(record.identifier)
        self._host.shell.audience.closed[record.identifier] = ClosedAssignment(
            self._old,
            self._host.people["Wanda"],
            self._host.people["Henrik"],
            fields=() if successor else (self._row,),
            successor=successor,
            successor_holder=successor_holder,
            successor_fields=(self._row,) if successor else (),
        )
        self._record = record
        world = self._host.world
        # A record arrives after the trusted time, so that a time limit reads its stamp as the
        # notaries would set it (D-371).
        world.minutes = max(world.minutes, (world.clock.now() - START) // dt.timedelta(minutes=1))
        world.arrive(record)

    def _state(self, assignment: AssignmentId) -> str:
        rows = self._host.world.rows("SELECT state FROM assignment WHERE id = ?", str(assignment))
        return str(rows[0][0])

    def _outcome(self) -> tuple[EscalatedField, ...]:
        henrik = self._host.people["Henrik"]
        return self._host.world.service.get_escalation_outcome(henrik, {self._row}).escalated

    def _told(self, name: str, kind: NoticeKind) -> bool:
        notices = self._host.shell.notices_of(self._host.people[name])
        return any(notice.kind is kind and notice.field in (None, self._row) for notice in notices)

    # -- Given and When -------------------------------------------------------------------------

    def _first_field(self) -> None:
        self._escalate(self._host.scene.fields[0])

    def _second_field(self) -> None:
        self._escalate(self._host.scene.fields[1])

    def _stated(self) -> None:
        # The limit of Wanda's role grant and the fact that Greta has not answered hold already.
        self._named("Greta", Role.EXPERT)

    def _limit_passes(self) -> None:
        world = self._host.world
        world.people.keys[world.key] = self._named("Nadia", Role.COORDINATOR)
        world.clock.advance(dt.timedelta(days=_LIMIT_DAYS, seconds=1))
        world.service.hand_back_overdue_assignments(world.clock.now())
        (record,) = world.outbox.appended[-1]
        self._closed(record)

    def _replaces(self) -> None:
        world = self._host.world
        world.clock.advance(dt.timedelta(days=2))
        greta = self._named("Greta", Role.EXPERT)
        world.service.reassign_assignment(
            self._named("Nadia", Role.COORDINATOR), self._old, greta, "Wanda is away", set()
        )
        (record,) = world.outbox.appended[-1]
        self._closed(record, successor_holder=greta)

    def _cancels(self) -> None:
        world = self._host.world
        world.service.cancel_assignment(
            self._named("Nadia", Role.COORDINATOR), self._old, "Wanda is away", set()
        )
        (record,) = world.outbox.appended[-1]
        self._closed(record)

    # -- Then -----------------------------------------------------------------------------------

    def _back_in_the_queue(self) -> bool:
        return self._outcome() == (
            EscalatedField(field=self._row, waits_for=WaitsFor.NEXT_REVIEW_BATCH),
        )

    def _handed_back(self) -> bool:
        self._outcome()  # The step names get_escalation_outcome before the rows are read.
        assert self._record is not None
        kept = self._host.world.rows(
            "SELECT reason FROM hand_back WHERE id = ?", str(self._record.identifier)
        )
        return self._state(self._old) == "Handed back" and kept == [
            (HandBackReason.HER_TIME_RAN_OUT.value,)
        ]

    def _reassigned(self) -> bool:
        self._outcome()
        return self._state(self._old) == "Reassigned"

    def _cancelled(self) -> bool:
        self._outcome()
        return self._state(self._old) == "Cancelled"

    def _issued_to_greta(self) -> bool:
        # The step names list_issued_assignments, which lists batch assignments alone, so the new
        # escalation is read from its rows.
        scene = self._host.scene
        nadia, greta = self._host.people["Nadia"], self._host.people["Greta"]
        self._host.world.service.list_issued_assignments(nadia, {scene.offer.batch})
        assert self._record is not None
        return self._host.world.rows(
            "SELECT a.holder, a.state, f.field_of_a_sequence FROM assignment a"
            " JOIN escalation_escalated_fields f ON f.escalation = a.id WHERE a.id = ?",
            str(self._record.identifier),
        ) == [(str(greta), "Issued", str(self._row))]

    def _names_no_greta(self) -> bool:
        nadia = self._host.people["Nadia"]
        self._host.world.service.list_issued_assignments(nadia, {self._host.scene.offer.batch})
        return not self._host.world.rows(
            "SELECT 1 FROM assignment a JOIN escalation_escalated_fields f ON f.escalation = a.id"
            " WHERE f.field_of_a_sequence = ? AND a.holder = ?",
            str(self._row),
            str(self._host.people["Greta"]),
        )

    def _told_of_the_limit(self) -> bool:
        return all(self._told(name, NoticeKind.TIME_LIMIT_PASSED) for name in ("Wanda", "Henrik"))

    def _told_of_the_replacement(self) -> bool:
        return (
            self._told("Wanda", NoticeKind.REPLACED)
            and self._told("Henrik", NoticeKind.REPLACED)
            and self._told("Greta", NoticeKind.BATCH_ASSIGNED)
        )

    def _told_of_the_cancellation(self) -> bool:
        return all(
            self._told(name, NoticeKind.ASSIGNMENT_CANCELLED) for name in ("Wanda", "Henrik")
        )

    def _wanda_and_henrik(self) -> bool:
        # E5 and the cancellation of E10 both state «PACHA tells "Wanda" and "Henrik"».
        assert self._record is not None
        if self._record.type == "HandBack":
            return self._told_of_the_limit()
        return self._told_of_the_cancellation()

    _GIVEN: ClassVar[Acts] = (
        (
            _text(
                'the expert "Henrik" escalated a guan field to "Wanda", a specialist in birds,'
                " on 14 October at 10:00"
            ),
            _first_field,
        ),
        (_text('the time limit of "Wanda" is 5 days'), _stated),
        (
            _text(
                'the expert "Henrik" escalated a guan field to "Wanda", a specialist in birds'
                " whose time limit is 5 days"
            ),
            _first_field,
        ),
        (_text('the expert "Greta" has not answered that field'), _stated),
        (_text('"Henrik" escalated another guan field to "Wanda"'), _second_field),
    )
    _WHEN: ClassVar[Acts] = (
        (
            _text('the 5 days run out at 10:00 on 19 October and "Wanda" has not answered'),
            _limit_passes,
        ),
        (
            _text(
                'two days later "Nadia", the coordinator, replaces "Wanda" on that assignment with'
                ' "Greta"'
            ),
            _replaces,
        ),
        (_text('"Nadia" cancels the assignment of "Wanda" before "Wanda" answers'), _cancels),
    )
    _THEN: ClassVar[Checks] = (
        (_text("PACHA returns the field to the review queue"), _back_in_the_queue),
        (
            _text(
                'PACHA closes the assignment of "Wanda" as Handed back, with the reason that the'
                " time ran out"
            ),
            _handed_back,
        ),
        (_text('PACHA tells "Wanda" and "Henrik"'), _wanda_and_henrik),
        (_text('PACHA closes the assignment of "Wanda" as Reassigned'), _reassigned),
        (
            _text('PACHA issues "Greta" a new assignment of the field, in the state Issued'),
            _issued_to_greta,
        ),
        (_text('PACHA tells "Wanda", "Greta" and "Henrik"'), _told_of_the_replacement),
        (_text('PACHA closes the assignment of "Wanda" as Cancelled'), _cancelled),
        (
            _text(
                "PACHA returns the field to the review queue, for the coordinator's next review"
                " batch"
            ),
            _back_in_the_queue,
        ),
        (_text('no assignment of the field names "Greta"'), _names_no_greta),
    )
