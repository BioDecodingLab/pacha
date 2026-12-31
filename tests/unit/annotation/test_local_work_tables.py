"""Unit tests of LocalWorkTables, the adapter that keeps Annotation's unsaved work on this computer.

The adapter keeps each person's unsaved work and each coordinator's last batch sizes in tables of
Annotation's own file that no replay clears, because the work is no record (D-1050). Each test
arranges the module's rows in its own data folder with ModuleFiles and opens the file as the core
does.
"""

import datetime as dt
import enum
import json
import sqlite3
import uuid
from collections.abc import Callable, Iterator
from contextlib import closing
from dataclasses import dataclass
from pathlib import Path
from typing import Final

import pytest
from hypothesis import given
from hypothesis import strategies as st

from pacha.annotation.local_work import LocalWorkTables
from pacha.annotation.subscriber import REBUILT
from pacha.annotation.tables import open_own_file
from pacha.shared_kernel.dtos import (
    BehaviourSpanView,
    BoxSummary,
    FieldAnswer,
    RaisedCount,
    SequenceAnswer,
    TrackAnswer,
    TrackEdit,
    UnsavedWork,
)
from pacha.shared_kernel.enumerations import (
    AnswerKind,
    AnswerOrigin,
    AssignmentKind,
    AssignmentState,
    BatchKind,
    BoxOrigin,
    TrackKind,
)
from pacha.shared_kernel.files import Module, database_digest
from pacha.shared_kernel.identifiers import (
    AssignmentId,
    BatchId,
    FieldOfASequenceId,
    MediaId,
    ObservationFieldId,
    PartitionLockId,
    PersonId,
    SequenceId,
    StationId,
    TrackId,
)
from pacha.shared_kernel.own_lock import open_file
from tests.support.annotation import PartitionWorld, station_scope
from tests.support.bus import arrival
from tests.support.module_files import ModuleFiles
from tests.support.partition_data import person

_ALMA: Final = person("Alma")
_BRUNA: Final = person("Bruna")
_CARLA: Final = person("Carla")
_SPECIES: Final = ObservationFieldId(uuid.UUID(int=7))
_NOON: Final = dt.datetime(2030, 1, 7, 12, 0, tzinfo=dt.UTC)
_MINUTE: Final = dt.timedelta(minutes=1)
_WORK_TABLES: Final = ("unsaved_answer", "unsaved_field_work", "last_batch_size", "closed_guide")
# Each read is one literal, so that no outside text reaches a statement.
_WORK_READS: Final = (
    "SELECT * FROM unsaved_answer ORDER BY annotator, sequence",
    "SELECT * FROM unsaved_field_work ORDER BY member, field_of_a_sequence",
    "SELECT * FROM last_batch_size ORDER BY coordinator, kind",
    "SELECT * FROM closed_guide ORDER BY person",
)


@pytest.fixture
def work(module_files: ModuleFiles) -> Iterator[LocalWorkTables]:
    with open_own_file(module_files.folder) as own:
        yield LocalWorkTables(own)


def _sequence() -> SequenceId:
    return SequenceId(uuid.uuid4())


def _first_and_second() -> tuple[SequenceId, SequenceId]:
    """Give two sequences whose identifiers sort ``first`` before ``second``.

    Each test of order expects ``(second, first)``, so a result in identifier order fails it.
    """
    return SequenceId(uuid.UUID(int=1)), SequenceId(uuid.UUID(int=2))


def _batch() -> BatchId:
    return BatchId(uuid.uuid4())


def _assignment(
    files: ModuleFiles,
    holder: PersonId,
    batch: BatchId | None,
    kind: AssignmentKind = AssignmentKind.ANNOTATION,
    *,
    issued_at: dt.datetime | None = None,
) -> AssignmentId:
    """Arrange an assignment of the holder, of the batch when one is given.

    Its row was issued when ``issued_at`` says, or before any work without it.
    """
    row: dict[str, object] = {"holder": holder, "kind": kind, "state": AssignmentState.ISSUED}
    if issued_at is not None:
        row["issued_at"] = issued_at
    assignment = files.arrange(Module.ANNOTATION, "assignment", row)[0]
    if batch is not None:
        link = {"id": assignment, "batch": batch, "covered_sequences": "[]"}
        files.arrange(Module.ANNOTATION, "batch_assignment", link)
    return AssignmentId(uuid.UUID(assignment))


def _hold(files: ModuleFiles, batch: BatchId, *sequences: SequenceId, held: bool = True) -> None:
    """Arrange the memberships of sequences in an annotation batch."""
    rows = [{"batch": batch, "sequence": sequence, "held": held} for sequence in sequences]
    files.arrange(Module.ANNOTATION, "batch_membership", *rows)


def _field_of(
    files: ModuleFiles, sequence: SequenceId, field: ObservationFieldId = _SPECIES
) -> FieldOfASequenceId:
    row = {"sequence": sequence, "field": field}
    return FieldOfASequenceId(
        uuid.UUID(files.arrange(Module.ANNOTATION, "field_of_a_sequence", row)[0])
    )


def _answer(sequence: SequenceId, *, tracks: int = 0, comment: str | None = None) -> SequenceAnswer:
    species = FieldAnswer(
        field=_SPECIES,
        kind=AnswerKind.VALUE,
        value="Tapirus pinchaque",
        doubt=None,
        origin=AnswerOrigin.CHOSEN_BY_ANNOTATOR,
        model=None,
    )
    span = BehaviourSpanView(behaviour="Come", start=dt.timedelta(0), end=dt.timedelta(seconds=3))
    return SequenceAnswer(
        sequence=sequence,
        track_answers=tuple(
            TrackAnswer(
                track=TrackId(uuid.uuid4()), field_answers=(species,), behaviour_spans=(span,)
            )
            for _ in range(tracks)
        ),
        blank=False,
        marked_camera_setup=False,
        raised_counts=(RaisedCount(species="Tapirus pinchaque", count=2),),
        comment=comment,
        time_on_screen=dt.timedelta(seconds=41),
        second_look_confirmed=False,
    )


def _work(*, tracks: int = 1, chosen: str | None = "Tapirus pinchaque") -> UnsavedWork:
    box = BoxSummary(
        media=MediaId(uuid.uuid4()),
        bbox_x=0.25,
        bbox_y=0.5,
        bbox_width=0.125,
        bbox_height=0.25,
        origin=BoxOrigin.PLACED_BY_PERSON,
    )
    edits = tuple(TrackEdit(track=None, kind=TrackKind.ANIMAL, boxes=(box,)) for _ in range(tracks))
    answers = _answer(_sequence(), tracks=tracks).track_answers
    return UnsavedWork(tracks=edits, track_answers=answers, chosen_value=chosen)


def _work_rows(connection: sqlite3.Connection) -> list[list[tuple[object, ...]]]:
    return [[tuple(row) for row in connection.execute(read)] for read in _WORK_READS]


def test_kept_answers_open_with_the_assignment_in_the_order_she_set_them_aside(
    module_files: ModuleFiles, work: LocalWorkTables
) -> None:
    batch = _batch()
    first, second = _first_and_second()
    _hold(module_files, batch, first, second)
    assignment = _assignment(module_files, _ALMA, batch)

    work.keep_answers(_ALMA, second, _answer(second, comment="two at dusk"))
    work.keep_answers(_ALMA, first, _answer(first))
    opened = work.open_work(assignment)

    assert opened.set_aside == (second, first)
    assert opened.answers[second] == _answer(second, comment="two at dusk")
    assert opened.fields == {}


def test_answers_that_an_earlier_version_kept_open_with_no_individual(
    module_files: ModuleFiles, work: LocalWorkTables
) -> None:
    batch, sequence = _batch(), _sequence()
    _hold(module_files, batch, sequence)
    assignment = _assignment(module_files, _ALMA, batch)
    kept = _answer(sequence, tracks=2)
    # The version before the answer on an individual wrote each track without that part (D-1114).
    text = json.loads(kept.model_dump_json())
    for track in text["track_answers"]:
        del track["individual"]
    row = {"annotator": _ALMA, "sequence": sequence, "answer": json.dumps(text), "place": 1}
    module_files.arrange(Module.ANNOTATION, "unsaved_answer", row)

    opened = work.open_work(assignment)

    assert opened.answers[sequence] == kept


def test_answers_kept_again_replace_the_earlier_ones_and_move_to_the_end(
    module_files: ModuleFiles, work: LocalWorkTables
) -> None:
    batch = _batch()
    first, second = _first_and_second()
    _hold(module_files, batch, first, second)
    assignment = _assignment(module_files, _ALMA, batch)
    work.keep_answers(_ALMA, first, _answer(first))
    work.keep_answers(_ALMA, second, _answer(second))

    work.keep_answers(_ALMA, first, _answer(first, comment="a calf behind"))
    opened = work.open_work(assignment)

    # The sequence returns at the end of the batch as she left it the last time (UC-02 V11.2).
    assert opened.set_aside == (second, first)
    assert opened.answers[first].comment == "a calf behind"


def test_a_sequence_is_either_left_open_or_set_aside_as_she_left_it_the_last_time(
    module_files: ModuleFiles, work: LocalWorkTables
) -> None:
    batch = _batch()
    first, second = _first_and_second()
    _hold(module_files, batch, first, second)
    assignment = _assignment(module_files, _ALMA, batch)
    work.keep_open_answers(_ALMA, assignment, _answer(first), _NOON)
    work.keep_answers(_ALMA, second, _answer(second))
    before = work.open_work(assignment)

    work.keep_answers(_ALMA, first, _answer(first))
    work.keep_open_answers(_ALMA, assignment, _answer(second), _NOON)
    after = work.open_work(assignment)

    # Setting a sequence aside ends its being left open, and opening it again ends its being set
    # aside (UC-02 E2, V11).
    assert (before.open_sequence, before.set_aside) == (first, (second,))
    assert (after.open_sequence, after.set_aside) == (second, (first,))


def test_the_sequences_left_open_come_with_the_time_of_her_last_change_the_latest_first(
    module_files: ModuleFiles, work: LocalWorkTables
) -> None:
    batch = _batch()
    first, second = _first_and_second()
    _hold(module_files, batch, first, second)
    assignment = _assignment(module_files, _ALMA, batch)
    work.keep_open_answers(_ALMA, assignment, _answer(second), _NOON)
    work.keep_open_answers(_ALMA, assignment, _answer(first), _NOON + _MINUTE)

    work.keep_open_answers(_ALMA, assignment, _answer(second), _NOON + 2 * _MINUTE)
    opened = work.open_work(assignment)

    assert list(opened.left_open.items()) == [
        (second, _NOON + 2 * _MINUTE),
        (first, _NOON + _MINUTE),
    ]


def test_work_left_open_comes_back_when_a_slow_clock_dated_it_before_the_issue(
    module_files: ModuleFiles, work: LocalWorkTables
) -> None:
    # PACHA started offline after a power cut had set the computer's clock back, so her change
    # carries a time before the issue of the assignment in which she made it (D-371, UC-02 E2.1).
    batch, sequence = _batch(), _sequence()
    _hold(module_files, batch, sequence)
    assignment = _assignment(module_files, _ALMA, batch, issued_at=_NOON)

    work.keep_open_answers(_ALMA, assignment, _answer(sequence), _NOON - _MINUTE)
    opened = work.open_work(assignment)

    assert opened.answers == {sequence: _answer(sequence)}
    assert opened.left_open == {sequence: _NOON - _MINUTE}


def test_work_left_open_in_an_earlier_assignment_on_the_same_batch_is_lost(
    module_files: ModuleFiles, work: LocalWorkTables
) -> None:
    # Her earlier assignment closed while the sequence was open, and that closing lost the work,
    # although a fast clock dated it after the issue of the second assignment (UC-02 E4, D-371).
    batch, sequence = _batch(), _sequence()
    _hold(module_files, batch, sequence)
    earlier = _assignment(module_files, _ALMA, batch, issued_at=_NOON - _MINUTE)
    work.keep_open_answers(_ALMA, earlier, _answer(sequence), _NOON + _MINUTE)

    taken_again = work.open_work(_assignment(module_files, _ALMA, batch, issued_at=_NOON))

    assert taken_again.answers == {}


def test_an_assignment_opens_no_work_of_another_person_or_of_a_sequence_its_batch_does_not_hold(
    module_files: ModuleFiles, work: LocalWorkTables
) -> None:
    batch, elsewhere = _batch(), _batch()
    held, left, outside = _sequence(), _sequence(), _sequence()
    _hold(module_files, batch, held)
    _hold(module_files, batch, left, held=False)
    _hold(module_files, elsewhere, outside)
    hers = _assignment(module_files, _ALMA, batch)
    no_batch = _assignment(module_files, _ALMA, None)
    for sequence in (held, left, outside):
        work.keep_answers(_ALMA, sequence, _answer(sequence))
    work.keep_answers(_BRUNA, held, _answer(held, comment="Bruna's"))

    opened = work.open_work(hers)

    # A sequence that a coordinator freed stays kept, yet the batch no longer holds it (UC-06 V8).
    assert opened.set_aside == (held,)
    assert opened.answers[held].comment is None
    assert work.open_work(no_batch).set_aside == ()
    assert work.open_work(AssignmentId(uuid.uuid4())).set_aside == ()


def _review_fields(
    files: ModuleFiles, batch: BatchId, sequence: SequenceId
) -> tuple[FieldOfASequenceId, FieldOfASequenceId, FieldOfASequenceId]:
    """Arrange the field a review batch holds, one that left it, and one of another review batch."""
    doubtful, left, other = (
        _field_of(files, sequence, ObservationFieldId(uuid.uuid4())) for _ in range(3)
    )
    held = [
        {"review_batch": batch, "field_of_a_sequence": doubtful, "held": True},
        {"review_batch": batch, "field_of_a_sequence": left, "held": False},
        {"review_batch": _batch(), "field_of_a_sequence": other, "held": True},
    ]
    files.arrange(Module.ANNOTATION, "held_field", *held)
    return doubtful, left, other


def _escalation(files: ModuleFiles, holder: PersonId, field: FieldOfASequenceId) -> AssignmentId:
    """Arrange an escalation of one field to the holder."""
    escalation = _assignment(files, holder, None, AssignmentKind.ESCALATION)
    files.arrange(Module.ANNOTATION, "escalation", {"id": escalation})
    link = {"escalation": escalation, "field_of_a_sequence": field}
    files.arrange(Module.ANNOTATION, "escalation_escalated_fields", link)
    return escalation


def _keep_work_on(
    work: LocalWorkTables, member: PersonId, *fields: FieldOfASequenceId
) -> dict[FieldOfASequenceId, UnsavedWork]:
    """Keep new work of the member on each field, in order, and give what was kept."""
    kept = {field: _work() for field in fields}
    for field, field_work in kept.items():
        work.keep_work(member, field, field_work)
    return kept


def _review(files: ModuleFiles, holder: PersonId, batch: BatchId) -> AssignmentId:
    return _assignment(files, holder, batch, AssignmentKind.REVIEW)


def test_field_work_opens_only_with_the_review_batch_or_escalation_that_holds_its_field(
    module_files: ModuleFiles, work: LocalWorkTables
) -> None:
    sequence = _sequence()
    annotation_batch, review_batch = _batch(), _batch()
    _hold(module_files, annotation_batch, sequence)
    doubtful, left, other_review = _review_fields(module_files, review_batch, sequence)
    escalated = _field_of(module_files, sequence)
    kept = _keep_work_on(work, _ALMA, doubtful, left, other_review, escalated)
    work.keep_work(_BRUNA, doubtful, _work(chosen="Mazama rufina"))

    escalation = work.open_work(_escalation(module_files, _ALMA, escalated))
    annotating = work.open_work(_assignment(module_files, _ALMA, annotation_batch))
    reviewing = work.open_work(_review(module_files, _ALMA, review_batch))

    # She sets a field aside only through a review batch or an escalation (set_aside_field P4),
    # so her annotation batch, which holds the field's sequence, opens none of that work. A review
    # batch claims the fields it holds now: one field left it, and another review batch of hers
    # holds a third field of the same sequence (UC-06 V5, UC-16 V5.1, UC-18).
    assert annotating.fields == {}
    assert reviewing.fields == {doubtful: kept[doubtful]}
    assert escalation.set_aside_fields == (escalated,)


def test_a_review_batch_opens_her_work_on_every_animal_of_a_field_it_holds(
    module_files: ModuleFiles, work: LocalWorkTables
) -> None:
    batch, sequence = _batch(), _sequence()
    held, another_animal = (_field_of(module_files, sequence) for _ in range(2))
    elsewhere = _field_of(module_files, _sequence())
    module_files.arrange(
        Module.ANNOTATION,
        "held_field",
        {"review_batch": batch, "field_of_a_sequence": held, "held": True},
    )
    kept = _keep_work_on(work, _ALMA, another_animal, elsewhere)

    reviewing = work.open_work(_review(module_files, _ALMA, batch))

    # The holding names the species of one animal and covers that of the other (UC-16 V4, V5.1).
    assert reviewing.fields == {another_animal: kept[another_animal]}


def _two_tracks_of_one_animal(
    files: ModuleFiles, sequence: SequenceId
) -> tuple[FieldOfASequenceId, FieldOfASequenceId]:
    """Arrange the species of a track that stays and of the track that joined it (UC-37)."""
    stays, joined = TrackId(uuid.uuid4()), TrackId(uuid.uuid4())
    rows = [{"sequence": sequence, "field": _SPECIES, "track": each} for each in (stays, joined)]
    named = files.arrange(Module.ANNOTATION, "field_of_a_sequence", *rows)
    files.arrange(Module.ANNOTATION, "removal_record", {"removed": joined, "counts_on": stays})
    on_the_animal, on_the_joined = (FieldOfASequenceId(uuid.UUID(each)) for each in named)
    return on_the_animal, on_the_joined


def _holding_two_fields(
    files: ModuleFiles, through: str, first: FieldOfASequenceId, second: FieldOfASequenceId
) -> AssignmentId:
    """Arrange a review batch or an escalation of Alma that holds two fields."""
    if through == "an escalation":
        escalation = _escalation(files, _ALMA, first)
        link = {"escalation": escalation, "field_of_a_sequence": second}
        files.arrange(Module.ANNOTATION, "escalation_escalated_fields", link)
        return escalation
    batch = _batch()
    for field in (first, second):
        holding = {"review_batch": batch, "field_of_a_sequence": field, "held": True}
        files.arrange(Module.ANNOTATION, "held_field", holding)
    return _review(files, _ALMA, batch)


@pytest.mark.parametrize("last", ["the animal's track", "the joined track"])
@pytest.mark.parametrize("through", ["a review batch", "an escalation"])
def test_work_on_two_tracks_of_one_animal_opens_once_as_she_left_it_last(
    module_files: ModuleFiles, work: LocalWorkTables, through: str, last: str
) -> None:
    animal, joined = _two_tracks_of_one_animal(module_files, _sequence())
    another = _field_of(module_files, _sequence())
    reviewing = _holding_two_fields(module_files, through, animal, another)
    first, second = (joined, animal) if last == "the animal's track" else (animal, joined)
    work.keep_open_work(_ALMA, first, _work(), assignment=reviewing, changed_at=_NOON)
    between = _keep_work_on(work, _ALMA, another)[another]
    kept = _work(chosen="Leopardus wiedii")
    work.keep_work(_ALMA, second, kept)

    opened = work.open_work(reviewing)

    # As on one track, the later work replaces the earlier and moves to the end, and a field set
    # aside is not left open (UC-16 E3, V5.2).
    assert opened.fields == {animal: kept, another: between}
    assert (opened.open_field, opened.set_aside_fields) == (None, (another, animal))


def test_an_answer_on_the_animal_drops_her_work_on_every_track_of_it_and_no_other_work(
    module_files: ModuleFiles, work: LocalWorkTables
) -> None:
    sequence = _sequence()
    animal, joined = _two_tracks_of_one_animal(module_files, sequence)
    another = _field_of(module_files, sequence)
    _keep_work_on(work, _ALMA, animal, joined, another)
    _keep_work_on(work, _BRUNA, joined)

    work.drop_work(_ALMA, animal)

    with closing(open_file(module_files.path(Module.ANNOTATION))) as reader:
        left = reader.execute("SELECT member, field_of_a_sequence FROM unsaved_field_work")
        assert set(left) == {(str(_ALMA), str(another)), (str(_BRUNA), str(joined))}


def test_field_work_opens_in_the_order_she_set_it_aside_and_a_field_kept_again_moves_to_the_end(
    module_files: ModuleFiles, work: LocalWorkTables
) -> None:
    batch = _batch()
    sequence = _sequence()
    first, second = (_field_of(module_files, sequence) for _ in range(2))
    held = [
        {"review_batch": batch, "field_of_a_sequence": field, "held": True}
        for field in (first, second)
    ]
    module_files.arrange(Module.ANNOTATION, "held_field", *held)
    reviewing = _review(module_files, _ALMA, batch)
    _keep_work_on(work, _ALMA, second, first)
    in_keep_order = work.open_work(reviewing).set_aside_fields

    again = _work(chosen="Leopardus wiedii")
    work.keep_work(_ALMA, second, again)
    opened = work.open_work(reviewing)

    # The fields she set aside return at the end of her review batch in the order she left them,
    # each with her work as she left it the last time (UC-16 V5.2).
    assert in_keep_order == (second, first)
    assert opened.set_aside_fields == (first, second)
    assert opened.fields[second] == again


def test_a_field_left_open_opens_with_her_last_change_until_she_sets_it_aside(
    module_files: ModuleFiles, work: LocalWorkTables
) -> None:
    batch = _batch()
    field = _review_fields(module_files, batch, _sequence())[0]
    reviewing = _review(module_files, _ALMA, batch)
    work.keep_work(_ALMA, field, _work())
    last = _work(chosen="Leopardus tigrinus")
    work.keep_open_work(_ALMA, field, last, assignment=reviewing, changed_at=_NOON)
    left = work.open_work(reviewing)

    work.keep_work(_ALMA, field, last)
    aside = work.open_work(reviewing)

    # The field holds one of the two states and never both (UC-16 E3, V5).
    assert (left.fields, left.fields_left_open) == ({field: last}, {field: _NOON})
    assert (left.open_field, left.set_aside_fields) == (field, ())
    assert (aside.fields, aside.fields_left_open) == ({field: last}, {})
    assert (aside.open_field, aside.set_aside_fields) == (None, (field,))


@pytest.mark.parametrize(
    ("state", "stays"),
    [
        (AssignmentState.ISSUED, True),
        (AssignmentState.BEING_WORKED, True),
        (AssignmentState.COMPLETE, True),
        (AssignmentState.REASSIGNED, False),
        (AssignmentState.HANDED_BACK, False),
        (AssignmentState.CANCELLED, False),
    ],
)
def test_field_work_left_open_is_lost_once_its_assignment_closes(
    module_files: ModuleFiles, work: LocalWorkTables, state: AssignmentState, *, stays: bool
) -> None:
    # The batch of UC-16 E8 closed while the field was open. The field was escalated to her by name
    # too, so the escalation finds the work only while the assignment in which she did it is open.
    batch = _batch()
    field = _review_fields(module_files, batch, _sequence())[0]
    reviewing = _review(module_files, _ALMA, batch)
    escalation = _escalation(module_files, _ALMA, field)
    mine = _work()
    work.keep_open_work(_ALMA, field, mine, assignment=reviewing, changed_at=_NOON)
    with open_own_file(module_files.folder) as own, own.transaction() as connection:
        connection.execute(
            "UPDATE assignment SET state = ? WHERE id = ?", (state.value, str(reviewing))
        )

    found = [work.open_work(held).fields for held in (reviewing, escalation)]

    assert found == [{field: mine} if stays else {}] * 2


def test_dropping_the_tracks_keeps_the_rest_of_her_work_on_the_sequence(
    module_files: ModuleFiles, work: LocalWorkTables
) -> None:
    batch, review_batch = _batch(), _batch()
    cleared, untouched = _sequence(), _sequence()
    _hold(module_files, batch, cleared, untouched)
    doubtful = _review_fields(module_files, review_batch, cleared)[0]
    hers, bruna = _assignment(module_files, _ALMA, batch), _assignment(module_files, _BRUNA, batch)
    reviewing = _review(module_files, _ALMA, review_batch)
    work.keep_open_answers(_ALMA, hers, _answer(cleared, tracks=2, comment="two deer"), _NOON)
    work.keep_answers(_ALMA, untouched, _answer(untouched, tracks=1))
    reviewed = _work(tracks=2)
    work.keep_work(_ALMA, doubtful, reviewed)
    work.keep_answers(_BRUNA, cleared, _answer(cleared, tracks=1))

    work.drop_tracks(_ALMA, cleared)
    opened = work.open_work(hers)
    taken_again = work.open_work(_assignment(module_files, _ALMA, batch))

    # The detector's tracks stay recorded, and her kept answer on the sequence loses its answers
    # on tracks (UC-02 V6.1). Clearing the proposals is an act of her annotation batch, so her work
    # on a field that her review batch holds keeps its tracks (UC-16 V5.1).
    assert opened.answers[cleared] == _answer(cleared, comment="two deer")
    # The sequence is still open on her screen, so the next session gives it first (UC-02 E2.1).
    assert opened.left_open == {cleared: _NOON}
    # It stays open in this assignment alone, so a later one on the batch does not show it (E4).
    assert list(taken_again.answers) == [untouched]
    assert len(opened.answers[untouched].track_answers) == 1
    assert work.open_work(reviewing).fields == {doubtful: reviewed}
    assert len(work.open_work(bruna).answers[cleared].track_answers) == 1


def test_dropping_tracks_where_she_kept_nothing_changes_no_row(
    module_files: ModuleFiles, work: LocalWorkTables
) -> None:
    sequence = _sequence()
    work.keep_answers(_BRUNA, sequence, _answer(sequence, tracks=1))
    with open_own_file(module_files.folder) as own:
        before = database_digest(own.connection)

    work.drop_tracks(_ALMA, sequence)

    with open_own_file(module_files.folder) as own:
        assert database_digest(own.connection) == before


def test_the_last_batch_size_is_kept_for_each_coordinator_and_kind(work: LocalWorkTables) -> None:
    assert work.last_batch_size(_ALMA, BatchKind.ANNOTATION) is None

    work.keep_batch_size(_ALMA, BatchKind.ANNOTATION, 120)
    work.keep_batch_size(_ALMA, BatchKind.REVIEW, 40)
    work.keep_batch_size(_ALMA, BatchKind.ANNOTATION, 80)

    assert work.last_batch_size(_ALMA, BatchKind.ANNOTATION) == 80
    assert work.last_batch_size(_ALMA, BatchKind.REVIEW) == 40
    assert work.last_batch_size(_BRUNA, BatchKind.ANNOTATION) is None


def test_the_guide_stays_closed_for_each_person_who_closed_it(
    module_files: ModuleFiles, work: LocalWorkTables
) -> None:
    work.mark_guide_closed(_ALMA)
    work.mark_guide_closed(_BRUNA)

    work.mark_guide_closed(_ALMA)

    # A second mark changes nothing, since she closed the guide already (UC-02 V18.1).
    with open_own_file(module_files.folder) as own:
        closed = sorted(person for (person,) in own.connection.execute(_WORK_READS[3]))
    assert closed == sorted([str(_ALMA), str(_BRUNA)])


def test_the_guide_reads_as_closed_only_for_the_person_who_closed_it(
    work: LocalWorkTables,
) -> None:
    before = work.guide_closed(_ALMA)

    work.mark_guide_closed(_ALMA)

    assert (before, work.guide_closed(_ALMA), work.guide_closed(_BRUNA)) == (False, True, False)


def test_dropping_a_proposal_leaves_every_row_of_the_file(
    module_files: ModuleFiles, work: LocalWorkTables
) -> None:
    sequence = _sequence()
    work.keep_batch_size(_ALMA, BatchKind.ANNOTATION, 60)
    work.keep_answers(_ALMA, sequence, _answer(sequence))
    with open_own_file(module_files.folder) as own:
        before = database_digest(own.connection)

    work.drop_proposal(_ALMA, PartitionLockId(uuid.uuid4()))

    # This computer keeps no proposal, and an abandoned partition keeps no size (UC-06 V4.2).
    with open_own_file(module_files.folder) as own:
        assert database_digest(own.connection) == before


_FIELD: Final = FieldOfASequenceId(uuid.UUID(int=11))
_SEQUENCE: Final = SequenceId(uuid.UUID(int=12))
_OPEN_IN: Final = AssignmentId(uuid.UUID(int=13))


@dataclass(frozen=True)
class _Change:
    """A change of the work, and the answers on tracks that its kept rows hold once it returns."""

    act: Callable[[LocalWorkTables], None]
    answers_on_tracks: int


def _keep_then_drop_tracks(work: LocalWorkTables) -> None:
    """Keep an answer with two answers on tracks, then clear the tracks of its sequence."""
    work.keep_answers(_ALMA, _SEQUENCE, _answer(_SEQUENCE, tracks=2))
    work.drop_tracks(_ALMA, _SEQUENCE)


def _keep_two_works_then_drop_one(work: LocalWorkTables) -> None:
    """Keep work of two people on one field, then drop the work of the first."""
    work.keep_work(_ALMA, _FIELD, _work())
    work.keep_work(_BRUNA, _FIELD, _work())
    work.drop_work(_ALMA, _FIELD)


CHANGES: Final = {
    "keep_answers": _Change(
        lambda work: work.keep_answers(_ALMA, _SEQUENCE, _answer(_SEQUENCE, tracks=1)), 1
    ),
    "keep_work": _Change(lambda work: work.keep_work(_ALMA, _FIELD, _work()), 0),
    "keep_open_work": _Change(
        lambda work: work.keep_open_work(
            _ALMA, _FIELD, _work(), assignment=_OPEN_IN, changed_at=_NOON
        ),
        0,
    ),
    "drop_work": _Change(_keep_two_works_then_drop_one, 0),
    "keep_batch_size": _Change(lambda work: work.keep_batch_size(_ALMA, BatchKind.REVIEW, 30), 0),
    "drop_tracks": _Change(_keep_then_drop_tracks, 0),
    "mark_guide_closed": _Change(lambda work: work.mark_guide_closed(_ALMA), 0),
}


def _answers_on_tracks(reader: sqlite3.Connection) -> int:
    rows = reader.execute("SELECT answer FROM unsaved_answer")
    return sum(len(SequenceAnswer.model_validate_json(str(text)).track_answers) for (text,) in rows)


@pytest.mark.parametrize("change", CHANGES.values(), ids=CHANGES.keys())
def test_each_change_is_committed_before_the_call_returns(
    module_files: ModuleFiles, work: LocalWorkTables, change: _Change
) -> None:
    change.act(work)

    # A second connection reads only committed rows, as PACHA's next start would (UC-02 E2, D-577).
    with closing(open_file(module_files.path(Module.ANNOTATION))) as reader:
        kept = sum(len(rows) for rows in _work_rows(reader))
        answers_on_tracks = _answers_on_tracks(reader)
    assert kept == 1
    assert answers_on_tracks == change.answers_on_tracks


def test_a_replay_of_annotation_s_records_leaves_the_work_in_place(tmp_path: Path) -> None:
    sequence = _sequence()
    with PartitionWorld.open(tmp_path) as world:
        work = LocalWorkTables(world.own)
        work.keep_answers(_ALMA, sequence, _answer(sequence, tracks=1))
        work.keep_work(_ALMA, _FIELD, _work())
        work.keep_batch_size(_ALMA, BatchKind.ANNOTATION, 80)
        work.mark_guide_closed(_ALMA)
        kept = _work_rows(world.own.connection)
        scope = station_scope(StationId(uuid.uuid4()))
        first = world.foreign_lock(_BRUNA, scope, sequence)
        rival = world.foreign_lock(_CARLA, scope, sequence)
        world.history.land(arrival(first, 5))
        world.bus.catch_up()

        # The rival's record lands before the checkpoint, so the subscriber clears the rows of
        # REBUILT and replays every arrived record (pacha.shared_kernel.bus).
        world.history.land(arrival(rival, 3))
        world.bus.catch_up()

        assert world.rows("SELECT holder FROM partition_lock") == [(str(_CARLA),)]
        assert _work_rows(world.own.connection) == kept
        assert work.last_batch_size(_ALMA, BatchKind.ANNOTATION) == 80


def test_no_replay_clears_the_tables_of_the_unsaved_work() -> None:
    assert set(_WORK_TABLES).isdisjoint(REBUILT)


_TEXT: Final = st.text(st.characters(codec="utf-8"), max_size=12)
_SPANS: Final = st.builds(
    BehaviourSpanView,
    behaviour=_TEXT,
    start=st.timedeltas(dt.timedelta(0), dt.timedelta(hours=1)),
    end=st.timedeltas(dt.timedelta(0), dt.timedelta(hours=1)),
)
_FIELD_ANSWERS: Final = st.builds(
    FieldAnswer,
    field=st.uuids().map(ObservationFieldId),
    kind=st.sampled_from(AnswerKind),
    value=st.none() | _TEXT,
    doubt=st.none() | _TEXT,
    origin=st.sampled_from(AnswerOrigin),
    model=st.none(),
)
_TRACK_ANSWERS: Final = st.lists(
    st.builds(
        TrackAnswer,
        track=st.uuids().map(TrackId),
        field_answers=st.lists(_FIELD_ANSWERS, max_size=2).map(tuple),
        behaviour_spans=st.lists(_SPANS, max_size=2).map(tuple),
    ),
    max_size=2,
).map(tuple)
_ANSWERS: Final = st.builds(
    SequenceAnswer,
    sequence=st.just(_SEQUENCE),
    track_answers=_TRACK_ANSWERS,
    blank=st.booleans(),
    marked_camera_setup=st.booleans(),
    raised_counts=st.lists(
        st.builds(RaisedCount, species=_TEXT, count=st.integers(0, 99)), max_size=2
    ).map(tuple),
    comment=st.none() | _TEXT,
    time_on_screen=st.timedeltas(dt.timedelta(0), dt.timedelta(hours=2)),
    second_look_confirmed=st.booleans(),
)
_FRACTIONS: Final = st.floats(0, 1, allow_nan=False)
_WORKS: Final = st.builds(
    UnsavedWork,
    tracks=st.lists(
        st.builds(
            TrackEdit,
            track=st.none() | st.uuids().map(TrackId),
            kind=st.sampled_from(TrackKind),
            boxes=st.lists(
                st.builds(
                    BoxSummary,
                    media=st.uuids().map(MediaId),
                    bbox_x=_FRACTIONS,
                    bbox_y=_FRACTIONS,
                    bbox_width=_FRACTIONS,
                    bbox_height=_FRACTIONS,
                    origin=st.sampled_from(BoxOrigin),
                ),
                max_size=2,
            ).map(tuple),
        ),
        max_size=2,
    ).map(tuple),
    track_answers=_TRACK_ANSWERS,
    chosen_value=st.none() | _TEXT,
)


@dataclass(frozen=True)
class _Kept:
    """An annotation batch's assignment and a review batch's assignment of one person."""

    work: LocalWorkTables
    annotating: AssignmentId
    reviewing: AssignmentId
    field: FieldOfASequenceId


@pytest.fixture(scope="module")
def kept(tmp_path_factory: pytest.TempPathFactory) -> Iterator[_Kept]:
    # Every example keeps the same sequence and field, so each one replaces the rows of the last,
    # and one file serves the property's examples, which run inside a single test.
    files = ModuleFiles(tmp_path_factory.mktemp("work"))
    batch, review_batch = _batch(), _batch()
    _hold(files, batch, _SEQUENCE)
    field = _review_fields(files, review_batch, _SEQUENCE)[0]
    annotating = _assignment(files, _ALMA, batch)
    reviewing = _review(files, _ALMA, review_batch)
    with open_own_file(files.folder) as own:
        yield _Kept(LocalWorkTables(own), annotating, reviewing, field)


@given(answer=_ANSWERS, field_work=_WORKS)
def test_any_kept_answer_and_field_work_open_unchanged(
    kept: _Kept, answer: SequenceAnswer, field_work: UnsavedWork
) -> None:
    kept.work.keep_answers(_ALMA, _SEQUENCE, answer)
    kept.work.keep_work(_ALMA, kept.field, field_work)

    annotating = kept.work.open_work(kept.annotating)
    reviewing = kept.work.open_work(kept.reviewing)

    assert annotating.answers == {_SEQUENCE: answer}
    assert reviewing.fields == {kept.field: field_work}


class _Act(enum.Enum):
    """What she does on the field open on her screen."""

    CHANGE = enum.auto()
    SET_ASIDE = enum.auto()
    ANSWER = enum.auto()


@dataclass(frozen=True)
class _TwoFields:
    """A review batch of two fields, and the folder that the next session opens again."""

    folder: Path
    work: LocalWorkTables
    reviewing: AssignmentId
    fields: tuple[FieldOfASequenceId, FieldOfASequenceId]


@pytest.fixture(scope="module")
def two_fields(tmp_path_factory: pytest.TempPathFactory) -> Iterator[_TwoFields]:
    # Each example drops the work of the last one before it starts, so one file serves them all.
    files = ModuleFiles(tmp_path_factory.mktemp("review"))
    batch, sequence = _batch(), _sequence()
    fields = (_field_of(files, sequence), _field_of(files, _sequence()))
    files.arrange(
        Module.ANNOTATION,
        "held_field",
        *({"review_batch": batch, "field_of_a_sequence": each, "held": True} for each in fields),
    )
    reviewing = _review(files, _ALMA, batch)
    with open_own_file(files.folder) as own:
        yield _TwoFields(files.folder, LocalWorkTables(own), reviewing, fields)


@given(acts=st.lists(st.tuples(st.sampled_from(_Act), st.integers(0, 1), _WORKS), max_size=6))
def test_a_session_that_stops_after_any_acts_leaves_the_last_work_she_kept(
    two_fields: _TwoFields, acts: list[tuple[_Act, int, UnsavedWork]]
) -> None:
    work = two_fields.work
    for field in two_fields.fields:
        work.drop_work(_ALMA, field)
    kept: dict[FieldOfASequenceId, UnsavedWork] = {}
    left_open: dict[FieldOfASequenceId, dt.datetime] = {}

    for minute, (act, place, done) in enumerate(acts):
        field, now = two_fields.fields[place], _NOON + minute * _MINUTE
        kept.pop(field, None)
        left_open.pop(field, None)
        if act is _Act.ANSWER:
            work.drop_work(_ALMA, field)
            continue
        kept[field] = done
        if act is _Act.CHANGE:
            left_open[field] = now
            work.keep_open_work(_ALMA, field, done, assignment=two_fields.reviewing, changed_at=now)
        else:
            work.keep_work(_ALMA, field, done)

    # The next session reads the file through a connection of its own (UC-16 E3.1).
    with open_own_file(two_fields.folder) as own:
        found = LocalWorkTables(own).open_work(two_fields.reviewing)
    assert list(found.fields.items()) == list(kept.items())
    assert list(found.fields_left_open.items()) == list(reversed(left_open.items()))
