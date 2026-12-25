"""The review cut against the module's file: the species that place a doubt and what stays out.

Each test seeds the rows that one rule reads and asks one query (UC-06 V5, E1; D-343, D-517,
D-938, D-1057).
"""

import dataclasses
import datetime as dt
import uuid
from collections.abc import Iterator
from pathlib import Path

import pytest

from pacha.annotation.domain import MediumFacts
from pacha.annotation.errors import NothingCanEnterBatch
from pacha.shared_kernel.dtos import BatchChange, BatchPart, BatchSummary, Period
from pacha.shared_kernel.enumerations import (
    AnswerKind,
    ChangeKind,
    FieldReaders,
    FieldState,
    FileState,
    LeftOutReason,
    PartitionCriterion,
    ReviewReason,
)
from pacha.shared_kernel.errors import InvalidInputError
from pacha.shared_kernel.identifiers import (
    BatchId,
    ModelId,
    ObservationFieldId,
    SequenceId,
    TrackId,
)
from tests.support.annotation import PartitionWorld, proposed_review
from tests.support.answers import insert_proposal
from tests.support.partition_data import field_id, hold, named
from tests.support.review_cut import ALMA, COUNT, FIRST_ENTRY, SCOPE, SPECIES, ReviewScene

_NEST = field_id("nest")
_A, _B, _C = (TrackId(uuid.UUID(int=number)) for number in (201, 202, 203))


@pytest.fixture(name="scene")
def _scene(tmp_path: Path) -> Iterator[ReviewScene]:
    """A survey with a species field, a count field and a species group of birds."""
    with PartitionWorld.open(tmp_path / "annotation") as world:
        yield ReviewScene(world)


def test_a_count_whose_open_species_names_two_birds_goes_to_the_birds(scene: ReviewScene) -> None:
    birds = scene.group("birds")
    jay, owl = scene.species("jay", birds), scene.species("owl", birds)
    sequence = scene.sequence()
    of_species = scene.row(sequence)
    scene.answer(of_species, jay)
    scene.answer(of_species, owl, by="Kurt")
    scene.doubt(sequence, COUNT)

    assert scene.groups() == ["birds"]


@pytest.mark.parametrize("second_group", ["small mammals", None])
def test_species_of_two_groups_or_one_in_none_give_no_group(
    scene: ReviewScene, second_group: str | None
) -> None:
    jay = scene.species("jay", scene.group("birds"))
    other = scene.species("other", None if second_group is None else scene.group(second_group))
    row = scene.doubt()
    scene.answer(row, jay)
    scene.answer(row, other, by="Kurt")

    assert scene.groups() == [None]


def test_an_unknown_and_a_value_of_no_species_leave_the_deer_to_place_the_doubt(
    scene: ReviewScene,
) -> None:
    deer = scene.species("deer", scene.group("large mammals"))
    blank = scene.value("blank")
    row = scene.doubt()
    scene.answer(row, deer)
    scene.answer(row, None, by="Kurt", kind=AnswerKind.UNKNOWN)
    scene.answer(row, None, by="Nora", kind=AnswerKind.NOT_VISIBLE)
    scene.answer(row, blank, by="Omar")

    assert scene.groups() == ["large mammals"]


def test_a_final_species_row_places_by_its_value_and_not_by_an_earlier_answer(
    scene: ReviewScene,
) -> None:
    jay = scene.species("jay", scene.group("birds"))
    deer = scene.species("deer", scene.group("large mammals"))
    row = scene.doubt()
    scene.answer(row, jay)
    scene.change(
        "UPDATE field_of_a_sequence SET state = ? WHERE id = ?", FieldState.FINAL, str(row)
    )
    scene.change(
        "INSERT INTO field_of_a_sequence_final_values (field_of_a_sequence, field_value)"
        " VALUES (?, ?)",
        str(row),
        str(deer),
    )

    assert scene.groups() == ["large mammals"]


def test_a_final_species_in_no_group_keeps_a_named_bird_from_placing_the_doubt(
    scene: ReviewScene,
) -> None:
    """Dropping the Final species would send another animal's species to the birds."""
    jay = scene.species("jay", scene.group("birds"))
    stray = scene.species("stray", None)
    sequence = scene.sequence()
    settled = scene.row(sequence, track=_A, state=FieldState.FINAL)
    scene.change(
        "INSERT INTO field_of_a_sequence_final_values (field_of_a_sequence, field_value)"
        " VALUES (?, ?)",
        str(settled),
        str(stray),
    )
    scene.answer(scene.doubt(sequence, track=_B), jay)
    scene.doubt(sequence, track=_A)

    assert scene.groups() == [None]


@pytest.mark.parametrize(
    "statement",
    [
        "UPDATE answer SET counted = 0 WHERE id = ?",
        "UPDATE answer SET state = 'Superseded' WHERE id = ?",
        "UPDATE observation SET arrived_at = NULL WHERE id = ?",
        "INSERT INTO discard_discarded_answers (discard, answer) VALUES ('d', ?)",
    ],
)
def test_an_answer_that_does_not_stand_names_no_species(scene: ReviewScene, statement: str) -> None:
    jay = scene.species("jay", scene.group("birds"))
    deer = scene.species("deer", scene.group("large mammals"))
    row = scene.doubt()
    scene.answer(row, deer)
    scene.change(statement, scene.answer(row, jay, by="Kurt"))

    assert scene.groups() == ["large mammals"]


@pytest.mark.parametrize("asked", [frozenset(), frozenset({ReviewReason.ANSWERS_DISAGREE})])
def test_doubts_on_the_species_of_two_animals_give_no_group(
    scene: ReviewScene, asked: frozenset[ReviewReason]
) -> None:
    """The row whose reason she did not ask for places the doubtful field too."""
    jay = scene.species("jay", scene.group("birds"))
    mouse = scene.species("mouse", scene.group("small mammals"))
    sequence = scene.sequence()
    scene.answer(scene.doubt(sequence, track=_A), jay)
    of_mouse = scene.doubt(sequence, track=_B, reason=ReviewReason.ANSWERS_DISAGREE, minutes=1)
    scene.answer(of_mouse, mouse)

    (batch,) = scene.propose(doubt_reasons=asked).batches

    assert (batch.species_group, len(batch.doubtful_fields)) == (None, 1)


@pytest.mark.parametrize(("track", "group"), [(_A, "birds"), (_C, None), (None, None)])
def test_a_doubt_takes_the_species_of_its_animal_or_else_of_the_whole_sequence(
    scene: ReviewScene, track: TrackId | None, group: str | None
) -> None:
    behaviour = scene.give_field(field_id("behaviour"))
    jay = scene.species("jay", scene.group("birds"))
    mouse = scene.species("mouse", scene.group("small mammals"))
    sequence = scene.sequence()
    scene.answer(scene.row(sequence, track=_A), jay)
    scene.answer(scene.row(sequence, track=_B), mouse)
    scene.doubt(sequence, behaviour, track=track)

    assert scene.groups() == [group]


def test_a_doubt_of_the_whole_sequence_takes_the_species_of_every_animal(
    scene: ReviewScene,
) -> None:
    """One species row describes no animal and another an animal, and both place the count."""
    jay = scene.species("jay", scene.group("birds"))
    mouse = scene.species("mouse", scene.group("small mammals"))
    sequence = scene.sequence()
    scene.answer(scene.row(sequence), jay)
    scene.answer(scene.row(sequence, track=_A), mouse)
    scene.doubt(sequence, COUNT)

    assert scene.groups() == [None]


def test_a_species_with_no_answer_and_an_organisation_with_no_group_give_no_group(
    scene: ReviewScene,
) -> None:
    """A model's proposal that nobody accepted is no answer, so it places nothing (D-938)."""
    proposed = scene.species("owl", scene.group("birds"))
    row = scene.doubt()
    model = ModelId(uuid.UUID(int=204))
    insert_proposal(scene.world, scene.sequences[0], str(row), (proposed, 0.9, model))
    jay = scene.species("jay", None)
    scene.answer(scene.doubt(), jay)

    (batch,) = scene.propose().batches

    assert (batch.species_group, len(batch.doubtful_fields)) == (None, 2)


def test_a_field_counts_once_under_each_of_its_causes(scene: ReviewScene) -> None:
    states = (FileState.UNVERIFIED, FileState.ERASED, FileState.AVAILABLE, FileState.AVAILABLE)
    for state in states:
        scene.doubt()
        sequence = scene.sequences[-1]
        facts = scene.world.reads.facts[sequence]
        scene.world.reads.facts[sequence] = dataclasses.replace(
            facts, media=(MediumFacts(state, is_night=False),)
        )
    withdrawn = scene.sequences[2]
    scene.world.reads.facts[withdrawn] = dataclasses.replace(
        scene.world.reads.facts[withdrawn], withdrawn=True
    )

    assert scene.left_out() == {
        LeftOutReason.MEDIUM_UNVERIFIED_OR_UNREADABLE: 1,
        LeftOutReason.EVERY_MEDIUM_IN_PAPELERA_OR_ERASED: 1,
        LeftOutReason.WITHDRAWN: 1,
    }


def test_the_period_and_the_fields_narrow_the_doubts_that_enter(scene: ReviewScene) -> None:
    """The second sequence was taken a day after the first, and the count is another field."""
    scene.doubt()
    scene.doubt()
    scene.doubt(of_field=COUNT)
    day = scene.world.reads.facts[scene.sequences[1]].captured_at.date()

    last = scene.world.reads.facts[scene.sequences[2]].captured_at.date()

    narrowed = scene.propose(fields=frozenset({SPECIES}), period=Period(start=day, end=last))

    assert narrowed.sequences_entering == 1
    assert [view.sequence for view in narrowed.batches[0].doubtful_fields] == [scene.sequences[1]]
    assert {g.reason: g.count for g in narrowed.left_out} == {LeftOutReason.FILTERS_LEAVE_OUT: 2}


@pytest.mark.parametrize("asked", [ReviewReason.FLAG, ReviewReason.ANSWERS_DISAGREE])
def test_a_field_with_two_reasons_enters_once_when_either_is_asked(
    scene: ReviewScene, asked: ReviewReason
) -> None:
    row = scene.doubt(reason=ReviewReason.FLAG)
    scene.queue(row, ReviewReason.ANSWERS_DISAGREE, minutes=5)

    (batch,) = scene.propose(doubt_reasons=frozenset({asked})).batches

    assert [view.reason for view in batch.doubtful_fields] == [asked]


@pytest.mark.parametrize("asked", [frozenset(), frozenset({ReviewReason.ANSWERS_DISAGREE})])
def test_the_latest_reason_asked_shows_and_the_earliest_entry_sets_the_wait(
    scene: ReviewScene, asked: frozenset[ReviewReason]
) -> None:
    newer = scene.doubt(minutes=2)
    older = scene.doubt(minutes=1)
    scene.queue(older, ReviewReason.ANSWERS_DISAGREE, minutes=9)
    scene.queue(newer, ReviewReason.ANSWERS_DISAGREE, minutes=3)

    (batch,) = scene.propose(doubt_reasons=asked).batches

    assert batch.sequences == (scene.sequences[1], scene.sequences[0])
    assert {view.reason for view in batch.doubtful_fields} == {ReviewReason.ANSWERS_DISAGREE}


def test_one_listed_animal_keeps_the_whole_doubtful_field_out(scene: ReviewScene) -> None:
    """The second row alone is on the list, so the expert who escalated it gets none of it."""
    sequence = scene.sequence()
    scene.doubt(sequence, track=_A)
    listed = scene.doubt(sequence, track=_B, minutes=5)
    scene.change(
        "UPDATE field_of_a_sequence SET needs_another_expert = 1 WHERE id = ?", str(listed)
    )

    assert scene.left_out() == {LeftOutReason.ON_COORDINATORS_LIST: 1}


def test_a_review_proposal_carries_no_untested_mark(scene: ReviewScene) -> None:
    """A review batch carries no model's proposal, whatever model is current."""
    scene.doubt()
    scene.world.reads.untested = True

    assert not scene.propose().model_unproven


def test_a_scope_with_no_waiting_field_holds_none(scene: ReviewScene) -> None:
    scene.sequence()

    assert scene.left_out() == {LeftOutReason.SCOPE_HOLDS_NONE: 0}


def test_a_field_of_an_open_annotation_batch_still_enters(scene: ReviewScene) -> None:
    scene.doubt()
    hold(scene.world, ALMA, (scene.sequences[0],), frozenset({SPECIES}), name="open")

    assert scene.propose().sequences_entering == 1


def test_a_held_field_stays_held_when_its_doubt_lies_on_another_animals_row(
    scene: ReviewScene,
) -> None:
    sequence = scene.sequence()
    held_row = scene.doubt(sequence, track=_A)
    scene.accept()
    scene.change(
        "UPDATE review_queue_entry SET waiting = 0 WHERE field_of_a_sequence = ?", str(held_row)
    )
    scene.doubt(sequence, track=_B, reason=ReviewReason.ANSWERS_DISAGREE, minutes=5)

    assert scene.left_out() == {LeftOutReason.HELD_BY_OPEN_BATCH: 1}
    held = scene.world.service.get_held_sequences(ALMA, scene.request())
    assert held.count == 1
    (summary,) = held.batches
    # The summary reads the reason over every row of the field, so it shows the later one.
    assert [view.reason for view in summary.doubtful_fields] == [ReviewReason.ANSWERS_DISAGREE]


def test_the_experts_check_holds_no_field_back(scene: ReviewScene) -> None:
    scene.doubt()
    scene.accept()
    scene.change("UPDATE review_batch SET is_experts_check = 1")

    assert scene.left_out() == {}
    assert scene.world.service.get_held_sequences(ALMA, scene.request()).count == 0


def _only(scene: ReviewScene, sequence: SequenceId) -> Period:
    """The period of one sequence's day, which narrows a request to that sequence."""
    day = scene.world.reads.facts[sequence].captured_at.date()
    return Period(start=day, end=day)


def test_accept_refuses_a_held_field_and_one_that_two_batches_name(scene: ReviewScene) -> None:
    scene.doubt()
    first, second = scene.sequences[0], scene.sequence()
    scene.doubt(second)
    scene.accept(period=_only(scene, first))
    lock = scene.lock()
    written = len(scene.world.outbox.appended)

    for batches, problem in (
        ([proposed_review(((first, SPECIES),))], "held by an open review batch"),
        (
            [
                proposed_review(((second, SPECIES),), key="one"),
                proposed_review(((second, SPECIES),), key="two"),
            ],
            "two proposed batches name one",
        ),
    ):
        with pytest.raises(ValueError, match=problem):
            scene.world.service.accept_partition(ALMA, lock, batches, 30)

    assert len(scene.world.outbox.appended) == written


def test_accept_still_takes_a_field_of_the_coordinators_list(scene: ReviewScene) -> None:
    """A coordinator may name a specialist on the batch of such a field (UC-19 V4)."""
    row = scene.doubt()
    scene.change("UPDATE field_of_a_sequence SET needs_another_expert = 1 WHERE id = ?", str(row))
    lock = scene.lock()

    scene.world.service.accept_partition(
        ALMA, lock, [proposed_review(((scene.sequences[0], SPECIES),))], 30
    )

    assert len(scene.world.service.list_created_batches(ALMA, lock)) == 1


def test_the_size_range_and_the_reminder_count_a_field_with_two_reasons_once(
    scene: ReviewScene,
) -> None:
    """The fields entered more than 3 days before the clock, so the reminder is due (D-343)."""
    row = scene.doubt()
    scene.queue(row, ReviewReason.ANSWERS_DISAGREE, minutes=1)
    reminder = scene.world.service.get_review_reminder(ALMA)

    assert reminder is not None
    assert reminder.fields_waiting == 1
    assert scene.world.service.get_batch_size_range(ALMA, SCOPE).max == 1


def test_the_reminder_leaves_out_the_fields_that_a_review_batch_holds(scene: ReviewScene) -> None:
    """The held field entered over a year ago and the free one a day ago, so nothing is due."""
    scene.doubt()
    scene.accept()
    scene.world.clock.advance(dt.timedelta(days=400))
    a_day_ago = scene.world.clock.now() - dt.timedelta(days=1)
    scene.doubt(minutes=(a_day_ago - FIRST_ENTRY) // dt.timedelta(minutes=1))

    assert scene.world.service.get_review_reminder(ALMA) is None


def test_the_reminder_gives_the_wait_of_the_oldest_field(scene: ReviewScene) -> None:
    scene.doubt()
    scene.doubt(minutes=60)

    reminder = scene.world.service.get_review_reminder(ALMA)

    assert reminder is not None
    assert reminder.longest_wait == scene.world.clock.now() - FIRST_ENTRY


def _change(kind: ChangeKind, batches: tuple[BatchId, ...], *parts: SequenceId) -> BatchChange:
    return BatchChange(
        kind=kind,
        batches=batches,
        parts=tuple(BatchPart(sequences=(part,)) for part in parts),
        sequences=(),
        reason=None,
        warning_confirmed=False,
    )


def _shown(batch: BatchSummary) -> tuple[object, ...]:
    """Give what a preview and a created batch must share: group, sequences, doubts and figures."""
    doubts = sorted((str(each.sequence), str(each.field)) for each in batch.doubtful_fields)
    return str(batch.species_group), batch.sequences, doubts, *_figures(batch)


def _figures(batch: BatchSummary) -> tuple[int, float, dict[ObservationFieldId, tuple[int, int]]]:
    """Give the answers a batch still needs, its share complete and the Final fields of each."""
    progress = {each.field: (each.final, each.asked) for each in batch.progress}
    return batch.answers_still_needed, batch.share_complete, progress


def _change_batches(
    scene: ReviewScene, kind: ChangeKind, batches: tuple[BatchId, ...], *parts: SequenceId
) -> dict[BatchId, str | None]:
    """Split or merge review batches, and give the group that each new batch shows.

    The preview that the coordinator confirms must show the batches that the act makes.
    """
    change = _change(kind, batches, *parts)
    preview = scene.world.service.list_batches_after_change(ALMA, change)
    lock = scene.lock()
    written = len(scene.world.outbox.appended)
    scene.world.service.change_batch(ALMA, lock, change)
    scene.world.arrive(*(each for act in scene.world.outbox.appended[written:] for each in act))
    made = scene.world.service.list_created_batches(ALMA, lock)
    assert sorted(map(_shown, preview), key=str) == sorted(map(_shown, made), key=str)
    return {batch.batch: batch.species_group for batch in made}


def test_a_split_keeps_the_group_and_a_merge_of_two_groups_shows_none(scene: ReviewScene) -> None:
    jay = scene.species("jay", scene.group("birds"))
    mouse = scene.species("mouse", scene.group("small mammals"))
    for value in (jay, jay, mouse):
        scene.answer(scene.doubt(), value)
    lock = scene.accept()
    birds, mice = sorted(
        scene.world.service.list_created_batches(ALMA, lock), key=lambda b: str(b.species_group)
    )

    split = _change_batches(scene, ChangeKind.SPLIT, (birds.batch,), *scene.sequences[:2])
    merged = _change_batches(scene, ChangeKind.MERGE, (mice.batch, next(iter(split))))

    assert list(split.values()) == ["birds", "birds"]
    assert list(merged.values()) == [None]


def test_two_batches_that_share_a_sequence_merge_into_one_that_holds_every_doubt(
    scene: ReviewScene,
) -> None:
    """A jay and a mouse place two doubtful fields of one sequence in two groups' batches."""
    jay = scene.species("jay", scene.group("birds"))
    mouse = scene.species("mouse", scene.group("small mammals"))
    shared = scene.sequence()
    scene.answer(scene.doubt(shared, track=_A), jay)
    scene.answer(scene.row(shared, track=_B), mouse)
    scene.doubt(shared, COUNT, track=_B)
    # One more doubt for each group, so that both batches ask the species and the count (D-513).
    counted = scene.sequence()
    scene.answer(scene.row(counted), jay)
    final = scene.doubt(counted, COUNT)
    scene.answer(scene.doubt(), mouse)
    lock = scene.accept()
    batches = tuple(b.batch for b in scene.world.service.list_created_batches(ALMA, lock))
    scene.change("UPDATE field_of_a_sequence SET state = 'Final' WHERE id = ?", str(final))
    # The rule ends the doubt of a field that it makes Final (D-731).
    scene.change(
        "UPDATE review_queue_entry SET waiting = 0 WHERE field_of_a_sequence = ?", str(final)
    )

    (merged,) = _change_batches(scene, ChangeKind.MERGE, batches)

    summary = scene.world.service.get_held_sequences(ALMA, scene.request()).batches
    assert [(b.batch, b.sequences, len(b.doubtful_fields)) for b in summary] == [(merged, 3, 4)]
    # One count of four doubtful fields is Final, and each of the three others waits for one answer.
    # Nobody doubted the species of the mouse on the shared sequence, so it waits for no expert.
    assert _figures(summary[0]) == (3, 0.25, {SPECIES: (0, 2), COUNT: (1, 2)})


def test_review_batches_of_other_fields_merge_neither_in_the_preview_nor_in_the_act(
    scene: ReviewScene,
) -> None:
    """A merge would hide the species doubt from the experts, behind the kept field (D-1021)."""
    nest = scene.give_field(_NEST, FieldReaders.COORDINATORS_ONLY)
    scene.doubt()
    scene.doubt(of_field=nest)
    lock = scene.accept()
    batches = tuple(b.batch for b in scene.world.service.list_created_batches(ALMA, lock))
    merge, new_lock = _change(ChangeKind.MERGE, batches), scene.lock()
    written = len(scene.world.outbox.appended)

    with pytest.raises(ValueError, match="the same fields"):
        scene.world.service.list_batches_after_change(ALMA, merge)
    with pytest.raises(ValueError, match="the same fields"):
        scene.world.service.change_batch(ALMA, new_lock, merge)

    assert len(scene.world.outbox.appended) == written


@pytest.mark.parametrize(("arrived", "name"), [(True, "birds"), (False, None)])
def test_the_record_of_a_new_batch_keeps_the_link_to_the_group(
    scene: ReviewScene, *, arrived: bool, name: str | None
) -> None:
    """The link stays when the group's row has not arrived, so the name shows once it does."""
    birds = scene.group("birds")
    jay = scene.species("jay", birds)
    for _ in range(2):
        scene.answer(scene.doubt(), jay)
    lock = scene.accept()
    (batch,) = scene.world.service.list_created_batches(ALMA, lock)
    link = birds if arrived else named("species group", "not yet arrived")
    scene.change("UPDATE review_batch SET cut_by = ?", str(link))

    _change_batches(scene, ChangeKind.SPLIT, (batch.batch,), *scene.sequences)

    bodies = [each.body for each in scene.world.outbox.appended[-1] if "cut_by" in each.body]
    assert [(body["species_group"], body["cut_by"]) for body in bodies] == [(name, str(link))] * 2


def test_a_review_batch_shows_the_reason_of_each_of_its_fields(scene: ReviewScene) -> None:
    sequence = scene.sequence()
    scene.doubt(sequence, reason=ReviewReason.FLAG)
    scene.doubt(sequence, COUNT, reason=ReviewReason.ANSWERS_DISAGREE, minutes=5)

    lock = scene.accept()

    (batch,) = scene.world.service.list_created_batches(ALMA, lock)
    assert {(view.field, view.reason) for view in batch.doubtful_fields} == {
        (SPECIES, ReviewReason.FLAG),
        (COUNT, ReviewReason.ANSWERS_DISAGREE),
    }


def test_the_fields_are_offered_while_one_doubtful_field_can_enter(scene: ReviewScene) -> None:
    scene.doubt()
    scene.accept()
    scene.doubt()

    assert scene.world.service.list_askable_fields(ALMA, SCOPE)


@pytest.mark.parametrize("cause", ["held", "on the coordinators' list", "withdrawn"])
def test_no_field_is_offered_when_no_doubtful_field_can_enter(
    scene: ReviewScene, cause: str
) -> None:
    """A waiting field that no batch may take is as good as none (UC-06 E1.1)."""
    scene.doubt()
    match cause:
        case "held":
            scene.accept()
        case "withdrawn":
            (sequence,) = scene.sequences
            facts = scene.world.reads.facts[sequence]
            scene.world.reads.facts[sequence] = dataclasses.replace(facts, withdrawn=True)
        case _:
            scene.change("UPDATE field_of_a_sequence SET needs_another_expert = 1")

    with pytest.raises(NothingCanEnterBatch):
        scene.world.service.list_askable_fields(ALMA, SCOPE)


@pytest.mark.parametrize(
    "release",
    ["UPDATE held_field SET held = 0", "UPDATE batch SET state = 'Cancelled'"],
)
def test_a_holding_that_ended_keeps_no_field_out(scene: ReviewScene, release: str) -> None:
    scene.doubt()
    scene.accept()
    scene.change(release)

    assert scene.left_out() == {}


def test_each_field_counts_under_the_first_of_its_causes(scene: ReviewScene) -> None:
    """A held field of a withdrawn sequence is held; a listed one of it is withdrawn."""
    scene.doubt()
    scene.accept()
    listed = scene.doubt()
    scene.change(
        "UPDATE field_of_a_sequence SET needs_another_expert = 1 WHERE id = ?", str(listed)
    )
    for sequence in scene.sequences:
        scene.world.reads.facts[sequence] = dataclasses.replace(
            scene.world.reads.facts[sequence], withdrawn=True
        )

    assert scene.left_out() == {
        LeftOutReason.HELD_BY_OPEN_BATCH: 1,
        LeftOutReason.WITHDRAWN: 1,
    }
    # Her own filter comes before the holding.
    assert scene.left_out(doubt_reasons=frozenset({ReviewReason.RANDOM_CHECK})) == {
        LeftOutReason.FILTERS_LEAVE_OUT: 2
    }


def test_the_queries_read_only_the_sequences_of_the_scope(scene: ReviewScene) -> None:
    scene.doubt()
    scene.accept()
    scene.doubt()
    held, waiting = scene.sequences
    scene.world.cover(SCOPE, waiting)

    assert scene.propose().sequences_entering == 1
    assert scene.left_out() == {}
    assert scene.world.service.get_held_sequences(ALMA, scene.request()).count == 0
    scene.world.cover(SCOPE, held)
    assert scene.left_out() == {LeftOutReason.HELD_BY_OPEN_BATCH: 1}


@pytest.mark.parametrize("query", ["list_left_out_groups", "get_held_sequences"])
def test_each_review_query_refuses_a_blind_request(scene: ReviewScene, query: str) -> None:
    scene.doubt()

    with pytest.raises(InvalidInputError, match="never blind"):
        getattr(scene.world.service, query)(ALMA, scene.request(blind=True))


def test_a_review_request_of_size_zero_is_refused(scene: ReviewScene) -> None:
    scene.doubt()

    with pytest.raises(ValueError, match="one or more"):
        scene.left_out(batch_size=0)


@pytest.mark.parametrize(
    ("readers", "fields"),
    [
        (FieldReaders.COORDINATORS_ONLY, [{SPECIES}, {_NEST}]),
        (FieldReaders.COORDINATORS_EXPERTS_AND_SPECIALISTS, [{SPECIES, _NEST}]),
    ],
)
def test_only_a_field_kept_to_coordinators_shares_a_batch_with_no_other_field(
    scene: ReviewScene, readers: FieldReaders, fields: list[set[ObservationFieldId]]
) -> None:
    nest = scene.give_field(_NEST, readers)
    sequence = scene.sequence()
    scene.doubt(sequence)
    scene.doubt(sequence, nest)

    batches = scene.propose(criterion=PartitionCriterion.BY_SURVEY).batches

    assert [batch.fields for batch in batches] == fields


def test_a_cut_by_survey_names_no_group_on_the_batches_it_creates(scene: ReviewScene) -> None:
    jay = scene.species("jay", scene.group("birds"))
    scene.answer(scene.doubt(), jay)

    lock = scene.accept(criterion=PartitionCriterion.BY_SURVEY)

    (batch,) = scene.world.service.list_created_batches(ALMA, lock)
    assert batch.species_group is None


def test_a_sequence_with_two_doubtful_fields_counts_once_before_and_after_it_is_held(
    scene: ReviewScene,
) -> None:
    sequence = scene.sequence()
    scene.doubt(sequence)
    scene.doubt(sequence, COUNT)

    entering = scene.propose().sequences_entering
    scene.accept()
    held = scene.world.service.get_held_sequences(ALMA, scene.request())

    assert (entering, held.count) == (1, 1)
