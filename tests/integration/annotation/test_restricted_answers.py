"""A field that a coordinator restricts while people answer it, over the module's own file.

The verdict reads the readers that the field had when each answer arrived, so it does not depend on
when this computer received it (UC-02 E15, D-955, D-1091).
"""

import datetime as dt
import json
import uuid
from collections.abc import Callable, Iterator
from pathlib import Path
from typing import Literal

import pytest

from pacha.annotation.late_answers import LATE_ACTS_DECISION
from pacha.annotation.restricted_answers import refuse_restricted_answers
from pacha.annotation.subscriber import judged_handlers
from pacha.shared_kernel.bus import reaction_name
from pacha.shared_kernel.dtos import BehaviourSpanView, RaisedCount, TrackAnswer, TrackView
from pacha.shared_kernel.enumerations import (
    AnswerDisposition,
    FieldReaders,
    NotCountedReason,
    NoticeKind,
    Role,
)
from pacha.shared_kernel.errors import InvalidInputError
from pacha.shared_kernel.files import to_column
from pacha.shared_kernel.identifiers import FieldOfASequenceId, ObservationFieldId, OrganisationId
from pacha.shared_kernel.records import Record, Verdict
from pacha.synchronisation.restricted_fields import ANSWER
from tests.support.annotation import PartitionWorld
from tests.support.annotation_founding import ORGANISATION, founding_record
from tests.support.annotation_records import created_field
from tests.support.answers import AnswerScene, give_field_record, given_value
from tests.support.bus import stamp_at
from tests.support.coordinators import FakeCoordinators
from tests.support.people_view_scene import promoted_scene
from tests.support.records import sample_record
from tests.support.seeded_escalations import seed_escalation
from tests.support.take import Scene


class _Restricting:
    """A scene whose species field a coordinator restricts to the coordinators."""

    def __init__(self, world: PartitionWorld, coordinators: FakeCoordinators) -> None:
        world.arrive(founding_record(world.clock))
        world.people.organisation = ORGANISATION
        self.world = world
        self.scene = AnswerScene.take(world)
        give_field_record(world, self.scene.listed)
        self.coordinator = Scene(world).person("Alma", Role.COORDINATOR)
        coordinators.coordinators.add(self.coordinator)

    def restrict(self) -> None:
        self.land(
            lambda: self.world.service.restrict_observation_field(
                self.coordinator,
                self.scene.listed,
                FieldReaders.COORDINATORS_ONLY,
                1,
                blank_answers=False,
                warning_confirmed=True,
            )
        )

    def answer_apart(self) -> list[Record]:
        # The records stay apart, as those of an outbox that has not been sent.
        given = (self.scene.chose(self.scene.values[0]), given_value(self.scene.number, "1"))
        with self.world.outbox.held() as records:
            self.scene.record(self.scene.answer_tracks({self.scene.track: given}))
        return records

    def land(self, act: Callable[[], None]) -> None:
        with self.world.outbox.held() as records:
            act()
        self.world.arrive_in_one_file(*records)

    def states(self) -> list[tuple[object, ...]]:
        return self.world.rows(
            "SELECT a.counted, a.state FROM answer a JOIN observation o ON o.id = a.id"
            " JOIN field_of_a_sequence f ON f.id = o.field_of_a_sequence WHERE f.field = ?"
            " ORDER BY a.counted DESC",
            str(self.scene.listed),
        )

    def verdicts(self) -> list[tuple[int, str | None]]:
        rows = self.world.rows(
            "SELECT a.counted, a.not_counted_reason FROM answer a"
            " JOIN observation o ON o.id = a.id"
            " JOIN field_of_a_sequence f ON f.id = o.field_of_a_sequence WHERE f.field = ?",
            str(self.scene.listed),
        )
        return [(int(str(c)), None if r is None else str(r)) for c, r in rows]


@pytest.fixture
def restricting(tmp_path: Path) -> Iterator[_Restricting]:
    coordinators = FakeCoordinators()
    with PartitionWorld.open(tmp_path, coordinators=coordinators) as world:
        yield _Restricting(world, coordinators)


_NOT_COUNTED = (0, NotCountedReason.ROLE_OR_ACCESS_ENDED.value)


def test_an_answer_that_arrived_before_the_restriction_keeps_counting(
    restricting: _Restricting,
) -> None:
    restricting.world.arrive(*restricting.answer_apart())

    restricting.restrict()

    assert restricting.verdicts() == [(1, None)]


def test_judging_the_field_again_keeps_an_answer_that_arrived_before_the_restriction(
    restricting: _Restricting,
) -> None:
    restricting.world.arrive(*restricting.answer_apart())
    restricting.restrict()
    ((field,),) = restricting.world.rows(
        "SELECT id FROM field_of_a_sequence WHERE field = ?", str(restricting.scene.listed)
    )

    # A later record on the same field has this done again, with the restriction already here.
    with restricting.world.own.transaction() as connection:
        refuse_restricted_answers(
            connection, restricting.world.people, FieldOfASequenceId(uuid.UUID(str(field)))
        )

    assert restricting.verdicts() == [(1, None)]


def test_an_answer_that_waits_for_its_species_loses_its_place_to_a_restriction_before_it(
    restricting: _Restricting,
) -> None:
    world, listed = restricting.world, restricting.scene.listed
    world.arrive(*restricting.answer_apart())
    ((field,),) = world.rows("SELECT id FROM field_of_a_sequence WHERE field = ?", str(listed))
    _seed_version(world, listed, _KEPT)

    with world.own.transaction() as connection:
        connection.execute("UPDATE answer SET counted = 0, stopped_by_species = 1")
        refuse_restricted_answers(
            connection, world.people, FieldOfASequenceId(uuid.UUID(str(field)))
        )

    # Without its mark, the answer stays out once the species is Final again (UC-48 E9).
    assert world.rows(
        "SELECT a.counted, a.not_counted_reason, a.stopped_by_species FROM answer a"
        " JOIN observation o ON o.id = a.id WHERE o.field_of_a_sequence = ?",
        str(field),
    ) == [(*_NOT_COUNTED, None)]


def test_an_answer_that_arrives_after_the_restriction_does_not_count(
    restricting: _Restricting,
) -> None:
    late = restricting.answer_apart()
    restricting.restrict()

    restricting.world.arrive(*late)

    assert restricting.verdicts() == [_NOT_COUNTED]


def test_a_late_answer_of_a_person_who_may_still_answer_counts(restricting: _Restricting) -> None:
    holder = restricting.scene.holder
    restricting.world.people.give(holder, Role.ANNOTATOR, Role.COORDINATOR)
    late = restricting.answer_apart()
    restricting.restrict()

    restricting.world.arrive(*late)

    assert restricting.verdicts() == [(1, None)]


def test_the_holder_learns_that_her_batch_lost_the_field(restricting: _Restricting) -> None:
    restricting.restrict()

    notice = restricting.world.service.get_assignment_notice(
        restricting.scene.holder, restricting.scene.assignment
    )

    assert notice.kind is NoticeKind.FIELD_RESTRICTED


def test_a_field_restricted_before_her_assignment_is_none_that_she_lost(
    restricting: _Restricting,
) -> None:
    restricting.restrict()
    with restricting.world.own.transaction() as connection:
        connection.execute("UPDATE assignment SET issued_at = '2031-01-01T00:00:00.000000+00:00'")

    with pytest.raises(InvalidInputError):
        restricting.world.service.get_assignment_notice(
            restricting.scene.holder, restricting.scene.assignment
        )


def test_a_late_answer_is_judged_although_its_field_s_row_follows_it(
    restricting: _Restricting,
) -> None:
    scene, world = restricting.scene, restricting.world
    with world.own.transaction() as connection:
        connection.execute("DELETE FROM field_of_a_sequence WHERE field = ?", (str(scene.listed),))
    late = restricting.answer_apart()
    restricting.restrict()

    # The answer lands before the record that creates the row of its field (D-1091).
    for record in sorted(late, key=lambda record: record.type == "FieldOfASequence"):
        world.arrive(record)

    assert restricting.verdicts() == [_NOT_COUNTED]


def test_a_holder_who_may_still_answer_the_field_has_no_notice(restricting: _Restricting) -> None:
    holder = restricting.scene.holder
    restricting.world.people.give(holder, Role.ANNOTATOR, Role.COORDINATOR)
    restricting.restrict()

    with pytest.raises(InvalidInputError):
        restricting.world.service.get_assignment_notice(holder, restricting.scene.assignment)


def test_the_handlers_of_answers_name_the_rule_so_an_earlier_file_replays(
    restricting: _Restricting,
) -> None:
    # A file whose rows were derived without the rule replays once (C52 of D-1079).
    handlers = judged_handlers(None)

    named = [handlers[kind](restricting.world.own) for kind in ("Answer", "FieldOfASequence")]

    rule = refuse_restricted_answers.__qualname__
    assert all(rule in reaction_name(each) for each in named)


def _early(second: int) -> str:
    # After the version that the scene seeds, and before every record that a test lands.
    return str(to_column(stamp_at(0) + dt.timedelta(seconds=second)))


def _seed_version(  # noqa: PLR0913  # pylint: disable=too-many-arguments  # The parts of one version.
    world: PartitionWorld,
    field: ObservationFieldId,
    readers: FieldReaders,
    arrived: str | None = None,
    *,
    counts: int = 1,
    identifier: str | None = None,
) -> None:
    with world.own.transaction() as connection:
        connection.execute(
            "INSERT INTO field_version (id, entity, record_type, number, supersedes, author, body,"
            " arrived_stamp, counts) VALUES (?, ?, 'ObservationField', 2, NULL, 'its author',"
            " ?, ?, ?)",
            (
                identifier or str(uuid.uuid4()),
                str(field),
                json.dumps({"readers": readers.value}),
                arrived or _early(1),
                counts,
            ),
        )


def test_a_revision_that_arrives_after_the_restriction_leaves_her_earlier_answer_counted(
    restricting: _Restricting,
) -> None:
    # The restriction is judged before the consensus rule reads the answer (UC-02 E15).
    restricting.world.arrive(*restricting.answer_apart())
    revision = restricting.answer_apart()
    restricting.restrict()

    restricting.world.arrive(*revision)

    assert restricting.states()[0] == (1, "Current")
    assert [counted for counted, _ in restricting.states()] == [1, 0]


def test_an_answer_refused_for_another_reason_keeps_it(restricting: _Restricting) -> None:
    late = restricting.answer_apart()
    restricting.restrict()
    restricting.land(
        lambda: restricting.world.service.cancel_batch(
            restricting.coordinator,
            restricting.scene.offer.batch,
            "wrong station",
            AnswerDisposition.KEEP,
        )
    )

    restricting.world.arrive(*late)

    assert restricting.verdicts() == [(0, NotCountedReason.ASSIGNMENT_CLOSED.value)]


_EXPERTS_TOO = FieldReaders.COORDINATORS_EXPERTS_AND_SPECIALISTS
_KEPT = FieldReaders.COORDINATORS_ONLY
_OPEN = FieldReaders.EVERY_MEMBER


@pytest.mark.parametrize(
    ("versions", "role", "counted"),
    [
        ([(_EXPERTS_TOO, 1)], Role.EXPERT, 1),
        ([(_EXPERTS_TOO, 1)], Role.SPECIALIST, 1),
        ([(_EXPERTS_TOO, 1)], Role.ANNOTATOR, 0),
        # The readers in force at the arrival decide, so a lifted restriction stops nothing.
        ([(_KEPT, 1), (_OPEN, 1)], Role.ANNOTATOR, 1),
        # A version that lost to an earlier rival restricts nothing (UC-43 E10).
        ([(_KEPT, 0)], Role.ANNOTATOR, 1),
    ],
)
def test_the_version_in_force_at_the_arrival_admits_the_roles_it_names(
    restricting: _Restricting,
    versions: list[tuple[FieldReaders, int]],
    role: Role,
    counted: int,
) -> None:
    scene, world = restricting.scene, restricting.world
    world.arrive(*restricting.answer_apart())
    world.people.give(scene.holder, role)
    for number, (readers, counts) in enumerate(versions):
        _seed_version(world, scene.listed, readers, _early(number + 1), counts=counts)

    with world.own.transaction() as connection:
        refuse_restricted_answers(
            connection,
            world.people,
            FieldOfASequenceId(uuid.UUID(scene.row_of(scene.listed))),
        )

    assert [counts for counts, _ in restricting.verdicts()] == [counted]


@pytest.mark.parametrize(("version", "counted"), [(1, 0), (2**128 - 1, 1)])
def test_two_records_with_one_stamp_are_ordered_by_their_identifiers(
    restricting: _Restricting, version: int, counted: int
) -> None:
    # Every computer takes the same order of two records that one file brought (D-694, D-1091).
    scene, world = restricting.scene, restricting.world
    world.arrive(*restricting.answer_apart())
    ((stamp,),) = world.rows(
        "SELECT o.arrived_at FROM observation o JOIN field_of_a_sequence f"
        " ON f.id = o.field_of_a_sequence WHERE f.field = ?",
        str(scene.listed),
    )
    _seed_version(world, scene.listed, _KEPT, str(stamp), identifier=str(uuid.UUID(int=version)))

    with world.own.transaction() as connection:
        refuse_restricted_answers(
            connection,
            world.people,
            FieldOfASequenceId(uuid.UUID(scene.row_of(scene.listed))),
        )

    assert [counts for counts, _ in restricting.verdicts()] == [counted]


@pytest.mark.parametrize(("minute", "counted"), [(10, 0), (30, 1)])
def test_the_roles_are_those_that_the_author_held_when_the_answer_arrived(
    restricting: _Restricting, tmp_path: Path, minute: int, counted: int
) -> None:
    # Nuno becomes a coordinator at minute 20 (D-370, D-1091).
    scene, world = restricting.scene, restricting.world
    (tmp_path / "roles").mkdir()
    with promoted_scene(tmp_path / "roles") as promoted:
        organisation: OrganisationId = promoted.authors.people.organisation
        answer = Scene(world).seed_answer(promoted.nuno, scene.sequence, scene.listed)
        with world.own.transaction() as connection:
            connection.execute(
                "UPDATE observation SET arrived_at = ? WHERE id = ?",
                (stamp_at(minute).isoformat(), answer),
            )
            connection.execute(
                "UPDATE observation_field SET organisation = ? WHERE id = ?",
                (str(organisation), str(scene.listed)),
            )
        _seed_version(world, scene.listed, _KEPT)

        with world.own.transaction() as connection:
            refuse_restricted_answers(
                connection,
                promoted.people,
                FieldOfASequenceId(uuid.UUID(scene.row_of(scene.listed))),
            )

    assert world.rows("SELECT counted FROM answer WHERE id = ?", answer) == [(counted,)]


def _escalate_to_holder(restricting: _Restricting, records: list[Record]) -> str:
    # Seed an escalation of the species field to the scene's holder, and make her answer on that
    # field name it, as the answer of an escalation's holder does (UC-19).
    scene = restricting.scene
    (row,) = (created_field(each) for each in records if each.type == "FieldOfASequence")
    escalation = seed_escalation(
        restricting.world.own, holder=scene.holder, sender=restricting.coordinator, field=row
    )
    for place, record in enumerate(records):
        if record.body.get("field_of_a_sequence") == str(row):
            body = {**record.body, "assignment": escalation}
            records[place] = record.model_copy(update={"body": body})
    return escalation


@pytest.mark.parametrize("answer_first", [False, True])
@pytest.mark.parametrize(("readers", "state"), [(_KEPT, "Issued"), (_OPEN, "Complete")])
def test_only_a_counted_answer_completes_an_escalation(
    restricting: _Restricting, readers: FieldReaders, state: str, *, answer_first: bool
) -> None:
    scene, world = restricting.scene, restricting.world
    with world.own.transaction() as connection:
        connection.execute("DELETE FROM field_of_a_sequence WHERE field = ?", (str(scene.listed),))
    world.people.give(scene.holder, Role.ANNOTATOR, Role.SPECIALIST)
    records = restricting.answer_apart()
    escalation = _escalate_to_holder(restricting, records)
    _seed_version(world, scene.listed, readers)

    for record in sorted(
        records, key=lambda record: (record.type == "FieldOfASequence") == answer_first
    ):
        world.arrive(record)

    assert world.rows("SELECT state FROM assignment WHERE id = ?", escalation) == [(state,)]


@pytest.mark.parametrize("answer_first", [False, True])
def test_a_refused_answer_gives_a_refused_field_no_arrival(
    restricting: _Restricting, *, answer_first: bool
) -> None:
    scene, world = restricting.scene, restricting.world
    with world.own.transaction() as connection:
        connection.execute("DELETE FROM field_of_a_sequence WHERE field = ?", (str(scene.listed),))
    records = restricting.answer_apart()
    restricting.restrict()

    for record in sorted(
        records, key=lambda record: (record.type == "FieldOfASequence") == answer_first
    ):
        refused = record.type == "FieldOfASequence"
        world.arrive(record, verdict=Verdict.NOT_COUNTED if refused else Verdict.COUNTS)

    assert world.rows(
        "SELECT refused, arrived_at FROM field_of_a_sequence WHERE field = ?", str(scene.listed)
    ) == [(1, None)]


def _keep_to_coordinators(world: PartitionWorld, field: ObservationFieldId) -> None:
    # The act itself would replay the file and drop the values that the scene seeds by hand.
    with world.own.transaction() as connection:
        connection.execute(
            "UPDATE observation_field SET readers = ? WHERE id = ?", (_KEPT.value, str(field))
        )


def _species_and_count(restricting: _Restricting) -> TrackAnswer:
    # A value of the field to restrict, with a span on it, and a value of another field.
    scene = restricting.scene
    return TrackAnswer(
        track=scene.track,
        field_answers=(scene.chose(scene.values[0]), given_value(scene.number, "2")),
        behaviour_spans=(
            BehaviourSpanView(
                behaviour=str(scene.values[0]), start=dt.timedelta(0), end=dt.timedelta(seconds=1)
            ),
        ),
    )


def _shown(tracks: tuple[TrackView, ...] | list[TrackView]) -> tuple[list[object], list[object]]:
    return (
        [answer.field for track in tracks for answer in track.field_answers],
        [span.behaviour for track in tracks for span in track.behaviour_spans],
    )


def test_the_work_that_she_set_aside_shows_no_value_of_the_restricted_field(
    restricting: _Restricting,
) -> None:
    # UC-02 E15.1: PACHA drops her values for that field from the sequences she set aside.
    scene, service = restricting.scene, restricting.world.service
    kept = _species_and_count(restricting)
    partial = scene.answer_tracks({scene.track: kept.field_answers})
    partial = partial.model_copy(update={"track_answers": (kept,)})
    service.set_aside_sequence(scene.holder, scene.assignment, scene.sequence, partial)
    _keep_to_coordinators(restricting.world, scene.listed)

    shown = service.get_next_sequence(scene.holder, scene.assignment)

    assert shown is not None
    assert _shown(shown.tracks) == ([scene.number], [])


@pytest.mark.parametrize(
    "kept_to_coordinators",
    [
        pytest.param("listed", id="the species field"),
        pytest.param("number", id="the count field"),
    ],
)
def test_the_work_that_she_set_aside_shows_no_raised_count_of_a_restricted_field(
    restricting: _Restricting, kept_to_coordinators: Literal["listed", "number"]
) -> None:
    # UC-02 E15.1: a raised count names a species and holds a value of the count field.
    scene, service = restricting.scene, restricting.world.service
    with restricting.world.own.transaction() as connection:
        connection.execute(
            "UPDATE observation_field SET camtrap_column = 'count' WHERE id = ?",
            (str(scene.number),),
        )
    partial = scene.answer_tracks({}).model_copy(
        update={"raised_counts": (RaisedCount(species=str(scene.values[0]), count=4),)}
    )
    service.set_aside_sequence(scene.holder, scene.assignment, scene.sequence, partial)
    field = scene.listed if kept_to_coordinators == "listed" else scene.number
    _keep_to_coordinators(restricting.world, field)

    shown = service.get_next_sequence(scene.holder, scene.assignment)

    assert shown is not None
    assert shown.kept is not None
    assert shown.kept.raised_counts == ()


def test_the_work_that_she_set_aside_keeps_its_raised_count_under_another_restriction(
    restricting: _Restricting,
) -> None:
    # UC-02 E15.1 drops only her values for the restricted field, here one that no count names.
    scene, service = restricting.scene, restricting.world.service
    raised = (RaisedCount(species=str(scene.values[0]), count=4),)
    partial = scene.answer_tracks({}).model_copy(update={"raised_counts": raised})
    service.set_aside_sequence(scene.holder, scene.assignment, scene.sequence, partial)
    _keep_to_coordinators(restricting.world, scene.number)

    shown = service.get_next_sequence(scene.holder, scene.assignment)

    assert shown is not None
    assert shown.kept is not None
    assert shown.kept.raised_counts == raised


def test_the_tracks_of_the_open_sequence_show_no_value_of_the_restricted_field(
    restricting: _Restricting,
) -> None:
    scene = restricting.scene
    restricting.world.arrive(*restricting.answer_apart())
    _keep_to_coordinators(restricting.world, scene.listed)
    restricting.world.media.orders[scene.sequence] = scene.media

    tracks = restricting.world.service.list_tracks(scene.holder, scene.sequence)

    assert _shown(tracks)[0] == [scene.number]


def test_the_tracks_of_the_open_sequence_give_no_individual_of_a_restricted_field(
    restricting: _Restricting,
) -> None:
    # UC-02 E15.1, D-955: the individual's field is a field that a coordinator may restrict.
    scene = restricting.scene
    restricting.world.arrive(*restricting.answer_apart())
    seen = str(uuid.uuid4())
    with restricting.world.own.transaction() as connection:
        connection.execute(
            "UPDATE observation_field SET kind = 'individual' WHERE id = ?", (str(scene.listed),)
        )
        connection.execute(
            "INSERT INTO individual"
            " (id, code, confirmed, state, sighting_count, species, version, record)"
            " VALUES (?, 'TAP-007', 1, 'Confirmed', 1, ?, 1, ?)",
            (seen, str(uuid.uuid4()), str(uuid.uuid4())),
        )
        connection.execute(
            "UPDATE observation SET named_individual = ? WHERE field_of_a_sequence IN"
            " (SELECT id FROM field_of_a_sequence WHERE field = ?)",
            (seen, str(scene.listed)),
        )
    restricting.world.media.orders[scene.sequence] = scene.media
    before = restricting.world.service.list_tracks(scene.holder, scene.sequence)
    _keep_to_coordinators(restricting.world, scene.listed)

    after = restricting.world.service.list_tracks(scene.holder, scene.sequence)

    assert [track.individual for track in (*before, *after)] == ["TAP-007", None]


@pytest.mark.parametrize("cause", ["Annotation", "the arrival check", "the arrival check, copied"])
def test_an_answer_that_a_coordinator_counted_stays_counted_once_the_field_is_judged_again(
    restricting: _Restricting, cause: str
) -> None:
    # The history hands an answer that the arrival check refused only once the decision counts it.
    # A copy states the decision, which its readers may not hold (CE-7, D-900).
    records = restricting.answer_apart()
    restricting.restrict()
    (answer,) = [
        each
        for each in records
        if each.body.get("field") == str(restricting.scene.listed) and each.type == ANSWER
    ]
    body = {"records": [str(answer.identifier)], "choice": "Count", "folder": "SharedFolder"}
    decision = sample_record(record_type=LATE_ACTS_DECISION).model_copy(update={"body": body})
    if cause == "Annotation":
        restricting.world.arrive(*records, decision)
    elif cause == "the arrival check":
        restricting.world.arrive(decision, *records)
    else:
        restricting.world.arrive(
            *(each.model_copy(update={"counted_by_decision": True}) for each in records)
        )
    counted = restricting.verdicts()
    ((field,),) = restricting.world.rows(
        "SELECT id FROM field_of_a_sequence WHERE field = ?", str(restricting.scene.listed)
    )

    with restricting.world.own.transaction() as connection:
        refuse_restricted_answers(
            connection, restricting.world.people, FieldOfASequenceId(uuid.UUID(str(field)))
        )

    assert (counted, restricting.verdicts()) == ([(1, None)], [(1, None)])
