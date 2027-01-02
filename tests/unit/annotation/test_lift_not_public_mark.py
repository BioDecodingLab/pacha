"""The rules of a coordinator's lift of the mark not public, and of its handler (UC-11 V5, D-966).

Each test arranges two marks on the media of one sequence (tests/support/marks.py), lifts, and
asserts on the records, the rows or the refusal; the world's folder goes with the test.
"""

import datetime as dt
import inspect
import uuid
from collections.abc import Iterator
from pathlib import Path

import pytest

from pacha.annotation import errors
from pacha.annotation.answer_records import NotPublicMarkHandler
from pacha.annotation.domain import NotPublicMark, NotPublicMarkId
from pacha.shared_kernel.enumerations import Role, TrackKind
from pacha.shared_kernel.errors import InvalidInputError
from pacha.shared_kernel.identifiers import (
    MediaId,
    ObservationId,
    PersonId,
    RecordId,
    SequenceId,
)
from pacha.shared_kernel.records import Verdict, new_record_id
from tests.support.annotation import PartitionWorld
from tests.support.bus import by_decision
from tests.support.coordinators import FakeCoordinators
from tests.support.marks import MarkScene, brought_photo_mark, proposal_mark
from tests.support.review_answers import ReviewScene


@pytest.fixture
def marked(tmp_path: Path) -> Iterator[MarkScene]:
    """Open a world with a reader of coordinators and two marks, and close it after the test."""
    with PartitionWorld.open(tmp_path, coordinators=FakeCoordinators()) as world:
        yield MarkScene.marked(world)


def _seed_person_answer(
    marked: MarkScene, *, state: str = "Current", sequence: SequenceId | None = None
) -> str:
    # An answer that chooses the value which shows a person, on the first sequence unless the
    # test names another (D-966).
    scene = marked.scene
    answer = scene.scene.seed_answer(
        scene.another_expert(), sequence or scene.sequence, scene.observation_field, state=state
    )
    with marked.world.own.transaction() as connection:
        connection.execute(
            "INSERT INTO observation_values (observation, field_value) VALUES (?, ?)",
            (answer, str(scene.person)),
        )
    return answer


def _seed_box_of_a_track(
    marked: MarkScene, kind: TrackKind, origin: str, *, state: str = "Current"
) -> tuple[str, str]:
    # An answer of plain values, current unless the test says otherwise, with one box on a new
    # track of the first sequence. The track's kind and origin are the test's, since a detected
    # track is no answer's (D-966).
    scene = marked.scene
    answer = scene.scene.seed_answer(
        scene.another_expert(), scene.sequence, scene.observation_field, state=state
    )
    track, box = str(uuid.uuid4()), str(uuid.uuid4())
    with marked.world.own.transaction() as connection:
        connection.execute(
            "INSERT INTO track (id, number, kind, origin, sequence, individual)"
            " VALUES (?, 2, ?, ?, ?, NULL)",
            (track, kind.value, origin, str(scene.sequence)),
        )
        connection.execute(
            "INSERT INTO bounding_box (id, box, kind, score, instant, medium, observation, track)"
            " VALUES (?, '[0.2,0.3,0.4,0.5]', 'placed', NULL, NULL, ?, ?, ?)",
            (box, str(scene.media[0]), answer, track),
        )
    return answer, box


def test_a_lift_is_one_record_for_each_mark_that_supersedes_the_mark_it_lifts(
    marked: MarkScene,
) -> None:
    """Q1: each record names the coordinator and replaces its mark's record (D-265, D-580)."""
    first, second = marked.marks
    marked.world.service.lift_not_public_mark(marked.coordinator, marked.medium_of(first))

    written = list(marked.world.outbox.appended[-1])

    assert [(r.type, r.author) for r in written] == [("NotPublicMark", marked.coordinator)]
    assert written[0].superseded_record == first.identifier
    assert written[0].body["lifted_by"] == str(marked.coordinator)
    assert written[0].body["medium"] == first.body["medium"]
    assert written[0].body["set_by"] == first.body["set_by"]
    assert second.identifier != written[0].superseded_record


def test_two_marks_on_one_medium_are_lifted_together(marked: MarkScene) -> None:
    """Q1 reads «for each mark of the medium that is not lifted»."""
    medium = marked.medium_of(marked.marks[0])
    with marked.world.own.transaction() as connection:
        connection.execute(
            "INSERT INTO not_public_mark (id, lifted, medium, lifted_by, set_by)"
            " VALUES (?, 0, ?, NULL, ?)",
            (str(new_record_id(marked.world.clock.now())), str(medium), str(uuid.uuid4())),
        )

    written = marked.lift(medium)

    assert len(written) == 2
    assert {r.superseded_record for r in written} >= {marked.marks[0].identifier}
    assert [lifted for lifted, _ in marked.mark_rows().values()].count(1) == 2


def test_a_mark_that_no_answer_set_is_kept_with_no_setter_and_lifted_with_the_others(
    marked: MarkScene,
) -> None:
    """UC-49 main-create.2: the detector's check of a brought photo names no answer (A61)."""
    medium = marked.medium_of(marked.marks[0])
    brought = brought_photo_mark(marked.world, medium, marked.scene.expert)
    marked.world.arrive(brought)
    assert marked.world.rows(
        "SELECT set_by FROM not_public_mark WHERE id = ?", str(brought.identifier)
    ) == [(None,)]

    written = marked.lift(medium)

    (lifted,) = (each for each in written if each.superseded_record == brought.identifier)
    assert lifted.body == {
        "medium": str(medium),
        "set_by": None,
        "lifted_by": str(marked.coordinator),
    }
    assert marked.mark_rows()[str(brought.identifier)] == (1, str(marked.coordinator))


def test_a_mark_whose_body_lacks_the_key_set_by_leaves_no_row(marked: MarkScene) -> None:
    """A mark writes `set_by` even when no answer set it, so a body without the key is damaged."""
    medium = marked.medium_of(marked.marks[0])
    brought = brought_photo_mark(marked.world, medium, marked.scene.expert)
    damaged = brought.model_copy(update={"body": {"medium": str(medium)}})

    marked.world.arrive(damaged)

    assert str(damaged.identifier) not in marked.mark_rows()


def test_the_lift_changes_only_the_marks_of_its_medium(marked: MarkScene) -> None:
    """The mark on the other medium stays, so that medium stays out of a package."""
    first, second = marked.marks

    marked.lift(marked.medium_of(first))

    assert marked.mark_rows() == {
        str(first.identifier): (1, str(marked.coordinator)),
        str(second.identifier): (0, None),
    }


def test_a_lift_of_a_mark_lifted_already_is_refused(marked: MarkScene) -> None:
    """P3: the medium holds no mark that is not lifted, so nothing is written."""
    medium = marked.medium_of(marked.marks[0])
    marked.lift(medium)
    before = len(marked.world.outbox.appended)

    with pytest.raises(InvalidInputError, match="no mark that is not lifted"):
        marked.world.service.lift_not_public_mark(marked.coordinator, medium)

    assert len(marked.world.outbox.appended) == before


def test_a_current_answer_that_holds_a_person_keeps_the_mark_and_is_named(
    marked: MarkScene,
) -> None:
    """X1: the refusal names the answer, and nothing is written."""
    answer = _seed_person_answer(marked)
    before = len(marked.world.outbox.appended)

    with pytest.raises(errors.AnswerHoldsPersonOrVehicle, match=answer):
        marked.world.service.lift_not_public_mark(
            marked.coordinator, marked.medium_of(marked.marks[0])
        )

    assert len(marked.world.outbox.appended) == before


def test_an_answer_that_is_not_current_or_was_deleted_keeps_nothing(marked: MarkScene) -> None:
    """Only a current answer holds the mark; a superseded or deleted one does not (X1)."""
    superseded = _seed_person_answer(marked, state="Superseded")
    deleted = _seed_person_answer(marked)
    with marked.world.own.transaction() as connection:
        connection.execute(
            "INSERT INTO removal_record (id, removed, arrived_at) VALUES ('gone', ?, NULL)",
            (deleted,),
        )

    written = marked.lift()

    assert superseded != deleted
    assert len(written) == 1


def test_a_current_answer_on_another_sequence_leaves_the_lift_free(marked: MarkScene) -> None:
    """X1 reads the answers of the medium's own sequence only (UC-11 V5.2)."""
    _seed_person_answer(marked, sequence=marked.scene.offer.sequences[1])

    written = marked.lift()

    assert len(written) == 1


@pytest.mark.parametrize("kind", [TrackKind.PERSON, TrackKind.VEHICLE])
def test_a_current_answer_that_drew_a_box_of_a_person_or_a_vehicle_keeps_the_mark_and_is_named(
    marked: MarkScene, kind: TrackKind
) -> None:
    """X1: the box leaves the marks that its answer sets, and nothing is written (UC-16 V8.2)."""
    scene = marked.scene
    scene.world.service.record_answer(
        scene.expert, scene.field, scene.value_answer(tracks=(scene.drawn(kind),))
    )
    written = list(marked.world.outbox.appended[-1])
    marked.world.arrive(*written)
    (answer,) = [each.identifier for each in written if each.type == "Answer"]
    before = len(marked.world.outbox.appended)

    with pytest.raises(errors.AnswerHoldsPersonOrVehicle, match=str(answer)):
        marked.world.service.lift_not_public_mark(
            marked.coordinator, marked.medium_of(marked.marks[0])
        )

    assert len(marked.world.outbox.appended) == before


@pytest.mark.parametrize("kind", [TrackKind.PERSON, TrackKind.VEHICLE])
def test_a_box_on_a_drawn_track_of_a_person_or_a_vehicle_keeps_the_mark_and_is_named(
    marked: MarkScene, kind: TrackKind
) -> None:
    """X1 reads the kind of each track of the sequence, so a drawn track holds the lift."""
    answer, _ = _seed_box_of_a_track(marked, kind, "drawn")

    with pytest.raises(errors.AnswerHoldsPersonOrVehicle, match=answer):
        marked.lift()


def test_a_drawn_track_of_an_animal_leaves_the_lift_free(marked: MarkScene) -> None:
    """Only a track of a person or a vehicle holds the mark."""
    _seed_box_of_a_track(marked, TrackKind.ANIMAL, "drawn")

    assert len(marked.lift()) == 1


@pytest.mark.parametrize("kind", [TrackKind.PERSON, TrackKind.VEHICLE])
def test_a_track_that_the_detector_found_leaves_the_lift_free(
    marked: MarkScene, kind: TrackKind
) -> None:
    """The detector's track is a proposal, so a lift overrides it (UC-11 V5, D-966)."""
    _seed_box_of_a_track(marked, kind, "detected")

    assert len(marked.lift()) == 1


def test_a_box_of_an_answer_that_is_not_current_leaves_the_lift_free(marked: MarkScene) -> None:
    """A superseded answer holds no person, and the other answers of the sequence take no box."""
    _seed_box_of_a_track(marked, TrackKind.PERSON, "drawn", state="Superseded")
    scene = marked.scene
    scene.scene.seed_answer(scene.another_expert(), scene.sequence, scene.observation_field)

    assert len(marked.lift()) == 1


def test_a_box_that_a_removal_hides_leaves_the_lift_free(marked: MarkScene) -> None:
    """A box that her waiting removal hides shows nothing, so the answer holds no person."""
    _, box = _seed_box_of_a_track(marked, TrackKind.PERSON, "drawn")
    with marked.world.own.transaction() as connection:
        connection.execute(
            "INSERT INTO removal_record (id, removed, arrived_at) VALUES ('hides', ?, NULL)",
            (box,),
        )

    assert len(marked.lift()) == 1


def test_an_answer_that_set_a_mark_keeps_it_until_the_answer_changes(marked: MarkScene) -> None:
    """The mark names its setter, an answer that is current, so the lift would undo that answer."""
    scene = marked.scene
    answer = scene.scene.seed_answer(
        scene.another_expert(), scene.sequence, scene.observation_field
    )
    with marked.world.own.transaction() as connection:
        connection.execute(
            "UPDATE not_public_mark SET set_by = ? WHERE id = ?",
            (answer, str(marked.marks[0].identifier)),
        )

    with pytest.raises(errors.AnswerHoldsPersonOrVehicle, match=answer):
        marked.lift()


def test_a_lift_from_an_author_who_was_no_coordinator_changes_no_row(marked: MarkScene) -> None:
    """The handler reads the role itself, as a guard behind the arrival check (UC-11 V5, QA-5)."""
    marked.coordinators.coordinators.clear()

    marked.lift()

    assert {lifted for lifted, _ in marked.mark_rows().values()} == {0}


@pytest.mark.parametrize("verdict", [Verdict.NOT_COUNTED])
def test_a_lift_that_the_arrival_check_refused_changes_no_row(
    marked: MarkScene, verdict: Verdict
) -> None:
    """A record that does not count lifts nothing (D-370)."""
    written = marked.lift(land=False)

    marked.world.arrive(*written, verdict=verdict)

    assert {lifted for lifted, _ in marked.mark_rows().values()} == {0}


def test_a_lift_that_waits_for_its_stamp_changes_no_row(marked: MarkScene) -> None:
    """The lift counts once it arrives, signed by her (UC-11 V5.2)."""
    marked.lift(land=False)

    assert {lifted for lifted, _ in marked.mark_rows().values()} == {0}


def test_the_first_lift_to_arrive_keeps_its_coordinator(marked: MarkScene) -> None:
    """A second coordinator's lift of the same mark changes nothing."""
    medium = marked.medium_of(marked.marks[0])
    first_lift = marked.lift(medium, land=False)
    other = PersonId(uuid.uuid4())
    marked.coordinators.coordinators.add(other)
    second_lift = first_lift[0].model_copy(
        update={
            "identifier": RecordId(uuid.uuid4()),
            "author": other,
            "body": {**first_lift[0].body, "lifted_by": str(other)},
        }
    )

    marked.world.arrive(*first_lift, second_lift)

    assert marked.mark_rows()[str(marked.marks[0].identifier)] == (1, str(marked.coordinator))


def test_the_lifted_row_names_the_author_of_the_record_whatever_the_body_says(
    marked: MarkScene,
) -> None:
    """Q1: the lift is signed by her, so the author decides who lifted, never the body."""
    (lift,) = marked.lift(land=False)
    other = PersonId(uuid.uuid4())

    marked.world.arrive(lift.model_copy(update={"body": {**lift.body, "lifted_by": str(other)}}))

    assert marked.mark_rows()[str(marked.marks[0].identifier)] == (1, str(marked.coordinator))


def test_a_lift_that_a_decision_counts_needs_an_author_who_was_a_coordinator(
    marked: MarkScene,
) -> None:
    """A former coordinator's late lift counts by the decision, and an expert's never (CE-7)."""
    (lift,) = marked.lift(land=False)
    mark = str(marked.marks[0].identifier)
    marked.coordinators.coordinators.clear()

    marked.world.arrive(by_decision(lift))
    by_an_expert = marked.mark_rows()[mark]
    marked.coordinators.former.add(marked.coordinator)
    again = lift.model_copy(update={"identifier": new_record_id(lift.time)})
    marked.world.arrive(by_decision(again))

    assert by_an_expert == (0, None)
    assert marked.mark_rows()[mark] == (1, str(marked.coordinator))


def test_a_lift_counts_for_nothing_where_no_reader_of_the_coordinators_is_wired(
    tmp_path: Path,
) -> None:
    """Nothing shows the author's right, so the handler leaves every mark as it is (UC-11 V5)."""
    with PartitionWorld.open(tmp_path) as world:
        scene = ReviewScene.take(world)
        coordinator = scene.another_expert(Role.COORDINATOR)
        world.arrive(*(proposal_mark(world, medium, scene.expert) for medium in scene.media))
        world.service.lift_not_public_mark(coordinator, scene.media[0])

        world.arrive(*world.outbox.appended[-1])

        rows = world.rows("SELECT lifted, lifted_by FROM not_public_mark")
    assert rows == [(0, None), (0, None)]


def test_the_handler_takes_its_reader_of_the_coordinators_from_its_caller() -> None:
    """A wiring that forgets the reader fails when it builds the handler (C10 of D-1066)."""
    reader = inspect.signature(NotPublicMarkHandler).parameters["coordinators"]

    assert reader.default is inspect.Parameter.empty


def test_a_lift_holds_against_the_proposal_of_its_mark_and_a_later_proposal_marks_again(
    marked: MarkScene,
) -> None:
    lifted = marked.marks[0]
    medium = str(lifted.body["medium"])
    unlifted = "SELECT id FROM not_public_mark WHERE medium = ? AND lifted_by IS NULL"
    marked.lift()

    marked.world.arrive(lifted)
    after_the_same = marked.world.rows(unlifted, medium)
    later = proposal_mark(marked.world, MediaId(uuid.UUID(medium)), marked.scene.expert)
    marked.world.arrive(later)

    assert after_the_same == []
    assert marked.world.rows(unlifted, medium) == [(str(later.identifier),)]


def test_a_lift_that_arrives_before_the_mark_lifts_it_when_the_mark_arrives(
    tmp_path: Path,
) -> None:
    """Records of two computers arrive in any order, and the row is the same (C52 of D-1079)."""
    with PartitionWorld.open(tmp_path / "a", coordinators=FakeCoordinators()) as world:
        scene = MarkScene.marked(world)
        lift = scene.lift(land=False)[0]
        mark = scene.marks[0]
    with PartitionWorld.open(
        tmp_path / "b", coordinators=FakeCoordinators({scene.coordinator})
    ) as other:
        other.arrive(lift)
        other.arrive(mark)
        rows = other.rows("SELECT id, lifted, lifted_by, medium, set_by FROM not_public_mark")

    assert rows == [
        (
            str(mark.identifier),
            1,
            str(scene.coordinator),
            mark.body["medium"],
            mark.body["set_by"],
        )
    ]


def test_a_second_handing_of_the_lift_leaves_the_same_rows(marked: MarkScene) -> None:
    """The upsert keeps the first lift, so a second handing changes no row (C52 of D-1079)."""
    written = marked.lift()
    before = marked.mark_rows()

    marked.world.arrive(*written)

    assert marked.mark_rows() == before


def test_a_lift_body_without_its_medium_changes_no_row(marked: MarkScene) -> None:
    """One wrong body must not hold back every record behind it (D-370)."""
    (lift,) = marked.lift(land=False)

    marked.world.arrive(lift.model_copy(update={"body": {"lifted_by": str(marked.coordinator)}}))

    assert {lifted for lifted, _ in marked.mark_rows().values()} == {0}


def test_a_lift_that_supersedes_nothing_changes_no_row(marked: MarkScene) -> None:
    """A lift names the mark's record, since the row's identifier is that record's."""
    (lift,) = marked.lift(land=False)

    marked.world.arrive(lift.model_copy(update={"superseded_record": None}))

    assert {lifted for lifted, _ in marked.mark_rows().values()} == {0}


def test_the_medium_of_a_lift_is_a_medium_the_scene_knows(marked: MarkScene) -> None:
    """The service reads the sequence of the medium through the media view (message 2)."""
    stranger = MediaId(uuid.uuid4())

    with pytest.raises(LookupError):
        marked.world.service.lift_not_public_mark(marked.coordinator, stranger)


def _mark(*, lifted: bool = False, lifted_by: PersonId | None = None) -> NotPublicMark:
    return NotPublicMark(
        id=NotPublicMarkId(new_record_id(dt.datetime(2030, 1, 7, tzinfo=dt.UTC))),
        lifted=lifted,
        medium=MediaId(uuid.uuid4()),
        lifted_by=lifted_by,
        set_by=ObservationId(uuid.uuid4()),
    )


def test_a_lifted_mark_names_the_coordinator_and_keeps_its_medium_and_its_setter() -> None:
    """The record of the lift holds the whole mark, with the coordinator (Q1, D-966)."""
    coordinator = PersonId(uuid.uuid4())
    mark = _mark()

    lifted = mark.lift(coordinator)

    assert (lifted.lifted, lifted.lifted_by) == (True, coordinator)
    assert (lifted.id, lifted.medium, lifted.set_by) == (mark.id, mark.medium, mark.set_by)
    assert lifted.body() == {
        "medium": str(mark.medium),
        "set_by": str(mark.set_by),
        "lifted_by": str(coordinator),
    }
    assert "lifted_by" not in mark.body()


def test_a_mark_that_is_lifted_already_cannot_be_lifted_again() -> None:
    """A second lift would give the mark a second coordinator."""
    first = PersonId(uuid.uuid4())

    with pytest.raises(ValueError, match="lifted already"):
        _mark(lifted=True, lifted_by=first).lift(PersonId(uuid.uuid4()))
