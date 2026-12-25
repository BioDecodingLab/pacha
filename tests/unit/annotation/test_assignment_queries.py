"""The queries that read how an assignment closed, what a hand-back does and who works what.

Each test arranges an annotator's assignment through the commands of UC-01 and UC-02, or a review
batch with an escalation, and changes the rows that no command writes yet, so a query reads the
state that the test names (UC-05, UC-42).
"""

import datetime as dt
import uuid
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path

import pytest

from pacha.annotation.errors import AssignmentAlreadyComplete, AssignmentNoLongerOpen
from pacha.shared_kernel.dtos import AssignmentFilter, Period
from pacha.shared_kernel.enumerations import (
    AnswerDisposition,
    AssignmentKind,
    AssignmentState,
    HandBackReason,
    ReadBy,
    Role,
)
from pacha.shared_kernel.errors import InvalidInputError
from pacha.shared_kernel.identifiers import (
    FieldOfASequenceId,
    PersonId,
)
from tests.support.annotation import PartitionWorld
from tests.support.assignment_acts import AssignmentActScene
from tests.support.batch_acts import REASON
from tests.support.review_queries import ReviewQueue
from tests.support.rows import copied_row
from tests.support.window_work import WindowWork

EVERYONE = AssignmentFilter(read_by=ReadBy.PERSON, batch=None, person=None, state=None, period=None)


@contextmanager
def scene_of(folder: Path, *, sequences: int = 2) -> Iterator[AssignmentActScene]:
    """Open a world with an annotator who answered every sequence of her batch."""
    with PartitionWorld.open(folder) as world:
        yield AssignmentActScene.open(world, sequences=sequences)


def test_a_complete_assignment_is_refused_before_a_cancelled_batch_is(tmp_path: Path) -> None:
    """X1 comes first: a Complete assignment of a cancelled batch says it is Complete."""
    with scene_of(tmp_path) as scene:
        scene.world.service.end_batch(scene.holder, scene.assignment)
        scene.act.land()
        scene.world.service.cancel_batch(
            scene.coordinator, scene.act.offer.batch, REASON, AnswerDisposition.KEEP
        )
        scene.act.land()
        with pytest.raises(AssignmentAlreadyComplete):
            scene.world.service.get_hand_back_preview(scene.holder, scene.assignment)


def test_a_closed_assignment_is_refused_whatever_closed_it(tmp_path: Path) -> None:
    """A hand-back that already counted leaves nothing to preview (UC-05 E2)."""
    with scene_of(tmp_path) as scene:
        scene.hand_back()
        scene.act.land()
        with pytest.raises(AssignmentNoLongerOpen):
            scene.world.service.get_hand_back_preview(scene.holder, scene.assignment)


def test_another_person_cannot_read_her_assignment(tmp_path: Path) -> None:
    """The queries of one assignment answer only the person who holds it (QA-5)."""
    with scene_of(tmp_path) as scene:
        other = scene.annotator("Oscar")
        service = scene.world.service
        for query in (service.get_hand_back_preview, service.get_hand_back_result):
            with pytest.raises(InvalidInputError):
                query(other, scene.assignment)
        # The closing of an assignment that still works is refused for its own reason, so the
        # check of the holder is read on a closed one.
        scene.hand_back()
        scene.act.land()
        with pytest.raises(InvalidInputError):
            service.get_assignment_closing(other, scene.assignment)


def test_the_preview_counts_what_she_answered_and_warns_of_an_answer_on_its_way(
    tmp_path: Path,
) -> None:
    """Two sequences answered make two; an answer with no arrival stamp makes the warning."""
    with scene_of(tmp_path) as scene:
        service = scene.world.service
        # The seeded answers of the later sequences have no arrival, as no cloud store handed them.
        with scene.world.own.transaction() as connection:
            connection.execute("UPDATE observation SET arrived_at = classification_timestamp")
        assert service.get_hand_back_preview(scene.holder, scene.assignment).answered == 2
        assert service.get_hand_back_preview(scene.holder, scene.assignment).outbox_warning is False
        with scene.world.own.transaction() as connection:
            connection.execute(
                "UPDATE observation SET arrived_at = NULL WHERE id IN"
                " (SELECT id FROM answer WHERE assignment = ? LIMIT 1)",
                (str(scene.assignment),),
            )
            connection.execute(
                "UPDATE answer SET counted = 0 WHERE id IN (SELECT a.id FROM answer a"
                " JOIN observation o ON o.id = a.id WHERE a.assignment = ? AND o.sequence = ?)",
                (str(scene.assignment), str(scene.act.offer.sequences[1])),
            )
        preview = service.get_hand_back_preview(scene.holder, scene.assignment)
        assert preview.answered == 1
        assert preview.outbox_warning is True
        assert HandBackReason.HER_TIME_RAN_OUT not in preview.reasons


def test_the_preview_gives_the_work_that_the_store_keeps_for_the_assignment(
    tmp_path: Path,
) -> None:
    """The sequence open in her window and the fields she set aside come from the work store."""
    with scene_of(tmp_path) as scene:
        sequence = scene.act.offer.sequences[0]
        field = FieldOfASequenceId(sequence)
        scene.world.work = WindowWork(sequence, field)
        scene.world.service = scene.world.wired(scene.world.media)
        preview = scene.world.service.get_hand_back_preview(scene.holder, scene.assignment)
        assert (preview.open_sequence, preview.open_field) == (sequence, field)
        assert preview.set_aside == ()
        assert preview.set_aside_fields == ()


def test_the_result_keeps_the_answers_that_count_and_reads_the_offer_and_the_space(
    tmp_path: Path,
) -> None:
    """A hand-back keeps every answer that counts, and the batch's rows say if it is on offer."""
    with scene_of(tmp_path) as scene:
        scene.hand_back()
        scene.act.land()
        scene.world.media.local[scene.act.offer.batch] = 4096
        with scene.world.own.transaction() as connection:
            connection.execute("UPDATE batch SET on_offer = 0")
            connection.execute(
                "UPDATE answer SET counted = 0 WHERE id IN"
                " (SELECT id FROM answer WHERE assignment = ? LIMIT 1)",
                (str(scene.assignment),),
            )
        result = scene.world.service.get_hand_back_result(scene.holder, scene.assignment)
        assert (result.state, result.batch_on_offer, result.space_freed) == (
            AssignmentState.HANDED_BACK,
            False,
            4096,
        )
        assert result.answers_kept == 3
        with scene.world.own.transaction() as connection:
            connection.execute("UPDATE batch SET on_offer = 1")
        assert scene.world.service.get_hand_back_result(
            scene.holder, scene.assignment
        ).batch_on_offer
        # A hand-back for a media problem holds the batch off the offer, whatever its flag says.
        with scene.world.own.transaction() as connection:
            connection.execute("UPDATE annotation_batch SET held_off_offer = 1")
        held = scene.world.service.get_hand_back_result(scene.holder, scene.assignment)
        assert held.batch_on_offer is False


@pytest.mark.parametrize("how", ["hand_back", "cancel", "reassign"])
def test_the_closing_names_when_and_why_the_assignment_closed(tmp_path: Path, how: str) -> None:
    """The view reads the reason of the closing that counted, whichever kind it was."""
    with scene_of(tmp_path) as scene:
        if how == "hand_back":
            scene.hand_back()
        elif how == "cancel":
            scene.cancel()
        else:
            scene.reassign(scene.annotator("Greta"))
        scene.act.land()
        closing = scene.world.service.get_assignment_closing(scene.holder, scene.assignment)
        expected = HandBackReason.NO_TIME.value if how == "hand_back" else REASON
        assert closing.reason == expected
        assert (
            closing.state
            is {
                "hand_back": AssignmentState.HANDED_BACK,
                "cancel": AssignmentState.CANCELLED,
                "reassign": AssignmentState.REASSIGNED,
            }[how]
        )
        stored = scene.world.rows(
            "SELECT closed_at FROM assignment_closing WHERE assignment = ?", str(scene.assignment)
        )
        assert closing.closed_at == dt.datetime.fromisoformat(str(stored[0][0]))


def test_a_complete_assignment_closed_when_it_completed_and_gave_no_reason(tmp_path: Path) -> None:
    """A Complete assignment has no closing row, so its own moment answers."""
    with scene_of(tmp_path) as scene:
        service = scene.world.service
        with pytest.raises(InvalidInputError):
            service.get_assignment_closing(scene.holder, scene.assignment)
        service.end_batch(scene.holder, scene.assignment)
        scene.act.land()
        closing = service.get_assignment_closing(scene.holder, scene.assignment)
        assert closing.state is AssignmentState.COMPLETE
        assert closing.reason is None
        stored = scene.world.rows("SELECT completed_at FROM assignment")
        assert closing.closed_at == dt.datetime.fromisoformat(str(stored[0][0]))


def test_the_history_of_each_batch_lists_only_the_escalations_of_that_batch(tmp_path: Path) -> None:
    """Two shown batches and one escalation: the escalation sits in the history of its batch."""
    with PartitionWorld.open(tmp_path) as world:
        queue = ReviewQueue.take(world)
        scene = queue.scene
        specialist = scene.another_expert(Role.SPECIALIST)
        scene.escalate_to(specialist, scene.field, time_limit=dt.timedelta(days=30))
        coordinator = scene.scene.person("coordinator", Role.COORDINATOR)
        with world.own.transaction() as connection:
            other, assignment = str(uuid.uuid4()), str(uuid.uuid4())
            copied_row(connection, "batch", id=other, code="ZZZ-other")
            copied_row(connection, "batch_assignment", id=assignment, batch=other)
            copied_row(connection, "assignment", id=assignment, kind="review")
        first, second = world.service.list_batch_histories(coordinator, EVERYONE)
        assert second.batch == "ZZZ-other"
        assert [len(each.escalations) for each in (first, second)] == [1, 0]
        entry = first.escalations[0]
        # The specialist has answered none of the one field that she received.
        assert (entry.progress.answered, entry.progress.total) == (0, 1)


def two_annotators(scene: AssignmentActScene) -> AssignmentActScene:
    """Let a second annotator take the batch, and name both for the report."""
    second = scene.second_annotator()
    scene.world.people.names[scene.holder] = "Alba"
    scene.world.people.names[second.holder] = "Hugo"
    scene.world.people.names[scene.coordinator] = "Celia"
    return second


def test_the_report_lists_each_assignment_with_its_progress_and_people(tmp_path: Path) -> None:
    """Every row names the holder and the issuer, and counts sequences answered over covered."""
    with scene_of(tmp_path) as scene:
        two_annotators(scene)
        rows = scene.world.service.list_assignments(scene.coordinator, EVERYONE)
        assert sorted(row.person for row in rows) == ["Alba", "Hugo"]
        alba = next(row for row in rows if row.person == "Alba")
        assert (alba.assignment, alba.holder, alba.batch_id) == (
            scene.assignment,
            scene.holder,
            scene.act.offer.batch,
        )
        assert (alba.kind, alba.progress.answered, alba.progress.total) == (
            AssignmentKind.ANNOTATION,
            2,
            2,
        )
        assert alba.issued_by == "Alba"
        assert alba.time_left is None
        assert alba.escalated_from is None


def test_the_report_sorts_by_the_holder_or_by_the_batch_and_filters_by_state(
    tmp_path: Path,
) -> None:
    """A filter keeps what it names, and reading by person orders by the holder's identifier."""
    with scene_of(tmp_path) as scene:
        second = two_annotators(scene)
        service = scene.world.service
        by_person = service.list_assignments(scene.coordinator, EVERYONE)
        holders = sorted([scene.holder, second.holder], key=str)
        assert [row.person for row in by_person] == [
            scene.world.people.names[holder] for holder in holders
        ]
        handed = EVERYONE.model_copy(update={"state": AssignmentState.HANDED_BACK})
        assert service.list_assignments(scene.coordinator, handed) == []
        mine = EVERYONE.model_copy(update={"person": second.holder})
        assert [row.person for row in service.list_assignments(scene.coordinator, mine)] == ["Hugo"]
        other = scene.act.another_batch(sequences=2)
        elsewhere = EVERYONE.model_copy(update={"batch": other.batch})
        assert service.list_assignments(scene.coordinator, elsewhere) == []
        here = EVERYONE.model_copy(update={"batch": scene.act.offer.batch})
        assert len(service.list_assignments(scene.coordinator, here)) == 2


def listed(scene: AssignmentActScene, report_filter: AssignmentFilter) -> list[str]:
    """Read the report on assignments and name the holder of each row."""
    rows = scene.world.service.list_assignments(scene.coordinator, report_filter)
    return [row.person for row in rows]


def test_reading_by_batch_orders_the_report_by_the_codes_of_the_batches(tmp_path: Path) -> None:
    """The holder with the larger identifier works the batch with the earlier code.

    Read by person, the report puts her second. Read by batch, it puts her first.
    """
    with scene_of(tmp_path) as scene:
        second = two_annotators(scene)
        world = scene.world
        batches = (scene.act.offer.batch, scene.act.another_batch(sequences=2).batch)
        codes = {str(row[0]): str(row[1]) for row in world.rows("SELECT id, code FROM batch")}
        earlier, later = sorted(map(str, batches), key=codes.__getitem__)
        holds = {scene.holder: scene.assignment, second.holder: second.assignment}
        low, high = sorted(holds, key=str)
        with world.own.transaction() as connection:
            for holder, batch in ((high, earlier), (low, later)):
                connection.execute(
                    "UPDATE batch_assignment SET batch = ? WHERE id = ?",
                    (batch, str(holds[holder])),
                )
        by_batch = EVERYONE.model_copy(update={"read_by": ReadBy.BATCH})
        assert listed(scene, EVERYONE) == [world.people.names[low], world.people.names[high]]
        assert listed(scene, by_batch) == [world.people.names[high], world.people.names[low]]


def test_the_report_marks_an_assignment_past_the_notice_and_reads_its_period(
    tmp_path: Path,
) -> None:
    """Hugo's assignment is silent for the notice's days; Alba's is not (UC-42 main.2)."""
    with scene_of(tmp_path) as scene:
        second = two_annotators(scene)
        now = scene.world.clock.now()
        with scene.world.own.transaction() as connection:
            for holder, silent in ((scene.holder, 8), (second.holder, 22)):
                connection.execute(
                    "UPDATE assignment SET last_answer_at = ?, issued_at = ? WHERE holder = ?",
                    (
                        (now - dt.timedelta(days=silent)).isoformat(timespec="microseconds"),
                        (now - dt.timedelta(days=30)).isoformat(timespec="microseconds"),
                        str(holder),
                    ),
                )
        rows = {
            row.person: row
            for row in scene.world.service.list_assignments(scene.coordinator, EVERYONE)
        }
        assert (rows["Alba"].past_notice, rows["Hugo"].past_notice) == (False, True)
        assert rows["Hugo"].last_answer_on == (now - dt.timedelta(days=22)).date()
        outside = EVERYONE.model_copy(
            update={
                "period": Period(
                    start=(now - dt.timedelta(days=90)).date(),
                    end=(now - dt.timedelta(days=40)).date(),
                )
            }
        )
        assert scene.world.service.list_assignments(scene.coordinator, outside) == []


def test_the_batch_history_lists_every_hand_back_and_replacement_of_a_shown_batch(
    tmp_path: Path,
) -> None:
    """A batch shows through its Being worked assignment, with the hand-back of another state."""
    with scene_of(tmp_path) as scene:
        second = two_annotators(scene)
        scene.hand_back()
        scene.act.land()
        shown = EVERYONE.model_copy(update={"state": AssignmentState.BEING_WORKED})
        histories = scene.world.service.list_batch_histories(scene.coordinator, shown)
        assert len(histories) == 1
        entry = histories[0].hand_backs[0]
        assert (entry.person, entry.reason, entry.note) == ("Alba", HandBackReason.NO_TIME, None)
        assert histories[0].people_replaced == ()
        assert (
            scene.world.service.list_batch_histories(
                scene.coordinator, EVERYONE.model_copy(update={"person": second.holder})
            )[0].batch
            == histories[0].batch
        )
        with scene.world.own.transaction() as connection:
            connection.execute(
                "UPDATE assignment SET state = 'Complete' WHERE holder = ?", (str(second.holder),)
            )
        assert scene.world.service.list_batch_histories(scene.coordinator, shown) == []


def test_an_escalation_is_listed_with_the_review_batch_that_its_field_left(tmp_path: Path) -> None:
    """The escalation row names its fields' review batch, and the history lists the escalation."""
    with PartitionWorld.open(tmp_path) as world:
        queue = ReviewQueue.take(world)
        scene = queue.scene
        specialist = scene.another_expert(Role.SPECIALIST)
        world.people.names[specialist] = "Sara"
        escalated = scene.escalate_to(specialist, scene.field, time_limit=dt.timedelta(days=30))
        issuer = world.rows("SELECT assigned_by FROM assignment WHERE kind = 'escalation'")[0][0]
        world.people.names[PersonId(uuid.UUID(str(issuer)))] = "Irene"
        coordinator = scene.scene.person("coordinator", Role.COORDINATOR)
        rows = world.service.list_assignments(coordinator, EVERYONE)
        escalation = next(row for row in rows if row.kind is AssignmentKind.ESCALATION)
        review = next(row for row in rows if row.kind is AssignmentKind.REVIEW)
        assert (escalation.assignment, escalation.holder, escalation.batch_id) == (
            escalated,
            specialist,
            scene.offer.batch,
        )
        assert escalation.person == "Sara"
        assert escalation.issued_by == "Irene"
        assert escalation.escalated_from == review.batch == escalation.batch
        assert (escalation.progress.answered, escalation.progress.total) == (0, 1)
        assert escalation.time_left is not None
        assert review.progress.total == 3
        assert review.escalated_from is None
        history = world.service.list_batch_histories(coordinator, EVERYONE)[0]
        assert [(e.assigned_by, e.holder) for e in history.escalations] == [("Irene", "Sara")]


def test_the_notice_of_the_report_is_the_organisations_setting_when_it_has_one(
    tmp_path: Path,
) -> None:
    """Hugo is silent for 22 days: past the default notice of 14, but not past one of 30."""
    with scene_of(tmp_path) as scene:
        two_annotators(scene)
        silent = (scene.world.clock.now() - dt.timedelta(days=22)).isoformat(
            timespec="microseconds"
        )
        with scene.world.own.transaction() as connection:
            connection.execute("UPDATE assignment SET last_answer_at = ?", (silent,))
        service = scene.world.service
        assert all(row.past_notice for row in service.list_assignments(scene.coordinator, EVERYONE))
        with scene.world.own.transaction() as connection:
            connection.execute(
                "INSERT INTO organisation_settings (id, organisation, assignment_idle_days,"
                " reminder_field_count, reminder_wait_days, national_threat_list,"
                " experts_check_size, calibration_clock_on, has_active_expert,"
                " calibration_schedule, experts_check)"
                " VALUES ('s', 'o', 30, 50, 3, NULL, 100, 0, 0, NULL, '{}')"
            )
        assert not any(
            row.past_notice for row in service.list_assignments(scene.coordinator, EVERYONE)
        )


def test_the_period_keeps_the_assignments_that_reached_their_state_inside_it(
    tmp_path: Path,
) -> None:
    """Both ends count: a period that starts after the day they were issued leaves them out."""
    with scene_of(tmp_path) as scene:
        two_annotators(scene)
        today = scene.world.clock.now().date()
        service = scene.world.service
        after = EVERYONE.model_copy(
            update={
                "period": Period(
                    start=today + dt.timedelta(days=1), end=today + dt.timedelta(days=9)
                )
            }
        )
        around = EVERYONE.model_copy(
            update={
                "period": Period(
                    start=today - dt.timedelta(days=1), end=today + dt.timedelta(days=1)
                )
            }
        )
        assert service.list_assignments(scene.coordinator, after) == []
        assert len(service.list_assignments(scene.coordinator, around)) == 2


def test_the_period_dates_each_assignment_by_the_moment_that_its_state_names(
    tmp_path: Path,
) -> None:
    """Being worked reads its opening, Complete its completion and a closed one its closing.

    A period of one day holds what reached its state on that day, so both ends count.

    Both assignments were issued 30 days ago and last answered yesterday, so a period that holds
    one of those moments finds nothing. Alba opened hers 20 days ago, and Hugo opened his 25 days
    ago and completed it 10 days ago. Then a hand-back closes Hugo's 5 days ago.
    """
    with scene_of(tmp_path) as scene:
        two_annotators(scene)
        now = scene.world.clock.now()
        service = scene.world.service

        def at(days: int) -> str:
            return (now - dt.timedelta(days=days)).isoformat(timespec="microseconds")

        def around(days: int) -> list[str]:
            day = (now - dt.timedelta(days=days)).date()
            period = Period(start=day, end=day)
            filtered = EVERYONE.model_copy(update={"period": period})
            return [row.person for row in service.list_assignments(scene.coordinator, filtered)]

        with scene.world.own.transaction() as connection:
            connection.execute(
                "UPDATE assignment SET issued_at = ?, last_answer_at = ?", (at(30), at(1))
            )
            connection.execute(
                "UPDATE assignment SET state = ?, opened_at = ?, completed_at = NULL"
                " WHERE holder = ?",
                (AssignmentState.BEING_WORKED.value, at(20), str(scene.holder)),
            )
            connection.execute(
                "UPDATE assignment SET state = ?, opened_at = ?, completed_at = ?"
                " WHERE holder <> ?",
                (AssignmentState.COMPLETE.value, at(25), at(10), str(scene.holder)),
            )
        assert (around(20), around(10), around(25), around(30), around(1)) == (
            ["Alba"],
            ["Hugo"],
            [],
            [],
            [],
        )
        with scene.world.own.transaction() as connection:
            connection.execute(
                "UPDATE assignment SET state = ? WHERE holder <> ?",
                (AssignmentState.HANDED_BACK.value, str(scene.holder)),
            )
            connection.execute(
                "INSERT INTO assignment_closing (id, closed_at, assignment)"
                " SELECT 'closing', ?, id FROM assignment WHERE holder <> ?",
                (at(5), str(scene.holder)),
            )
        assert (around(10), around(5)) == ([], ["Hugo"])


def test_the_progress_of_a_review_counts_a_field_that_left_the_batch_after_she_answered(
    tmp_path: Path,
) -> None:
    """She answered one of three doubtful fields and it stopped being doubtful: 1 of 3."""
    with PartitionWorld.open(tmp_path) as world:
        queue = ReviewQueue.take(world)
        scene = queue.scene
        scene.scene.seed_answer(
            scene.expert, scene.sequence, scene.observation_field, assignment=scene.assignment
        )
        with world.own.transaction() as connection:
            connection.execute(
                "UPDATE held_field SET held = 0 WHERE field_of_a_sequence = ?", (str(scene.field),)
            )
        coordinator = scene.scene.person("coordinator", Role.COORDINATOR)
        [row] = world.service.list_assignments(coordinator, EVERYONE)
        assert (row.progress.answered, row.progress.total) == (1, 3)


def test_the_progress_of_an_escalation_counts_her_counted_answers_on_the_fields_she_received(
    tmp_path: Path,
) -> None:
    """An answer on another field, or one that does not count, adds nothing."""
    with PartitionWorld.open(tmp_path) as world:
        queue = ReviewQueue.take(world)
        scene = queue.scene
        specialist = scene.another_expert(Role.SPECIALIST)
        scene.escalate_to(specialist, scene.field)
        coordinator = scene.scene.person("coordinator", Role.COORDINATOR)

        def escalated_progress() -> tuple[int, int]:
            rows = world.service.list_assignments(coordinator, EVERYONE)
            escalation = next(row for row in rows if row.kind is AssignmentKind.ESCALATION)
            return escalation.progress.answered, escalation.progress.total

        other = scene.offer.sequences[1]
        scene.scene.seed_answer(specialist, other, scene.observation_field)
        assert escalated_progress() == (0, 1)
        answer = scene.scene.seed_answer(specialist, scene.sequence, scene.observation_field)
        assert escalated_progress() == (1, 1)
        with world.own.transaction() as connection:
            connection.execute("UPDATE answer SET counted = 0 WHERE id = ?", (answer,))
        assert escalated_progress() == (0, 1)
