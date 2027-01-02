"""The subscriber writes each case of the consensus rule into the field's row (D-235, D-273).

The annotators answer through the real service and their records land through the real bus, so
each row is the one that every computer derives from the same records. The scene's list field
stands for the cases: its first value becomes a species, sensitive or not, or its two values take
the Camtrap DP terms blank and animal of «Tipo de observación» (D-277, D-741). A fake people
view gives the experts on hand from the arrival of each grant's record (C12 of D-1066).
"""

import datetime as dt
import uuid
from collections.abc import Iterator
from pathlib import Path

import pytest

from pacha.annotation.answer_records import ANSWER, AnswerHandler
from pacha.annotation.consensus.field_states import FieldJudge, answered_field
from pacha.shared_kernel.enumerations import AssignmentKind, BoxKind, ClassificationMethod, Role
from pacha.shared_kernel.identifiers import PersonId
from pacha.shared_kernel.records import new_record_id
from tests.support.annotation import PartitionWorld
from tests.support.annotation_records import check_every_landing
from tests.support.clock import START
from tests.support.consensus import FakeExperts, FoundedBatch, Voter, VoteScene
from tests.support.take import Scene

_COLUMNS = (
    "state",
    "answers_still_needed",
    "final_under_waiver",
    "names_sensitive_species",
    "disputed_blank",
    "needs_another_expert",
)


@pytest.fixture
def experts() -> FakeExperts:
    """The people view's grants, none at first."""
    return FakeExperts()


@pytest.fixture
def scene(tmp_path: Path, experts: FakeExperts) -> Iterator[VoteScene]:
    """A founded organisation whose batch of one sequence its first annotator took."""
    with PartitionWorld.open(tmp_path / "world", experts=experts) as world:
        yield VoteScene.found(world)


def _row(scene: VoteScene) -> tuple[object, ...]:
    row = scene.field_row()
    return tuple(row[column] for column in _COLUMNS)


def _voters(scene: VoteScene, count: int) -> list[Voter]:
    return [scene.first, *(scene.annotator() for _ in range(count - 1))]


def _answer(scene: VoteScene, voters: list[Voter], value: int = 0) -> None:
    for voter in voters:
        scene.answer(voter, scene.answers.values[value])
    scene.arrive_written()


def _next_arrival(scene: VoteScene) -> dt.datetime:
    # The fake world stamps each arrival one minute after the last (tests/support/bus.py).
    return START + dt.timedelta(minutes=scene.world.minutes + 1)


def _between_arrivals(scene: VoteScene) -> dt.datetime:
    # Half a minute after the last arrival, so the next record lands after it.
    return START + dt.timedelta(minutes=scene.world.minutes, seconds=30)


def _detect(scene: VoteScene, arrived: dt.datetime = START) -> None:
    # The detector placed a box on the sequence's track, which disputes a blank from the arrival
    # of the proposal that the box belongs to (UC-02 V6, D-247).
    _box(scene, BoxKind.DETECTED, arrived)


def _box(scene: VoteScene, kind: BoxKind, arrived: dt.datetime) -> None:
    # A detected box belongs to the detector's proposal; a placed or filled box belongs to an
    # annotator's answer (D-469).
    method = (
        ClassificationMethod.MACHINE if kind is BoxKind.DETECTED else ClassificationMethod.HUMAN
    )
    observation = str(uuid.uuid4())
    with scene.world.own.transaction() as connection:
        connection.execute(
            "INSERT INTO observation (id, classification_method, classification_timestamp,"
            " arrived_at, number_value, sequence, field_of_a_sequence, named_individual)"
            " VALUES (?, ?, ?, ?, NULL, ?, ?, NULL)",
            (
                observation,
                method.value,
                arrived.isoformat(),
                arrived.isoformat(),
                str(scene.answers.sequence),
                str(scene.field_row()["id"]),
            ),
        )
        connection.execute(
            "INSERT INTO bounding_box (id, box, kind, score, instant, medium, observation, track)"
            " VALUES (?, '[0.1,0.1,0.2,0.2]', ?, 0.41, NULL, ?, ?, ?)",
            (
                str(uuid.uuid4()),
                kind.value,
                str(scene.answers.media[0]),
                observation,
                str(scene.answers.track),
            ),
        )


# A sensitive species' species field (D-741, D-948).


def test_three_annotators_who_name_a_sensitive_species_wait_for_an_expert(
    scene: VoteScene, experts: FakeExperts
) -> None:
    experts.grant(Role.EXPERT, START)
    voters = _voters(scene, 3)
    scene.make_species(sensitive=True)

    _answer(scene, voters)

    assert _row(scene) == ("Open", 1, 0, 1, 0, 0)


def test_the_same_answers_on_a_species_that_is_not_sensitive_are_final(
    scene: VoteScene, experts: FakeExperts
) -> None:
    experts.grant(Role.EXPERT, START)
    voters = _voters(scene, 3)
    scene.make_species(sensitive=False)

    _answer(scene, voters)

    assert _row(scene) == ("Final", 0, 0, 0, 0, 0)


# The waiver of an absent expert (D-273, D-947).


def test_annotators_make_a_flagged_field_final_while_no_expert_is_active(
    scene: VoteScene,
) -> None:
    voters = _voters(scene, 4)
    flagger = scene.annotator()
    scene.flag(flagger)

    _answer(scene, voters)

    assert _row(scene) == ("Final", 0, 1, 0, 0, 0)


def test_a_take_that_arrives_after_its_answer_keeps_the_waiver_of_the_field(
    scene: VoteScene,
) -> None:
    # The take judges the field of the earlier answer again, and no expert is active then either.
    world, voters = scene.world, _voters(scene, 4)
    scene.flag(scene.annotator())
    person = world.people.give(PersonId(uuid.uuid4()), Role.ANNOTATOR)
    take = Scene(world).foreign_take(person, scene.answers.offer)
    with world.outbox.held() as written:
        scene.answer(voters[0])
    hers = {"classified_by": str(person), "assignment": str(take.identifier)}
    early = [
        each.model_copy(
            update={
                "identifier": new_record_id(each.time),
                "author": person,
                "body": {**each.body, **hers},
            }
        )
        for each in list(written)  # pylint: disable=not-an-iterable  # held() yields a list.
        if each.type == ANSWER
    ]
    _answer(scene, voters)
    world.arrive(*early)
    before = _row(scene)

    world.arrive(take)

    assert before == _row(scene) == ("Final", 0, 1, 0, 0, 0)


def test_a_flagged_field_waits_while_an_expert_is_active(
    scene: VoteScene, experts: FakeExperts
) -> None:
    experts.grant(Role.EXPERT, START)
    voters = _voters(scene, 4)
    flagger = scene.annotator()
    scene.flag(flagger)

    _answer(scene, voters)

    (organisation,) = scene.world.rows(
        "SELECT organisation FROM observation_field WHERE id = ?", str(scene.answers.listed)
    )
    assert _row(scene) == ("Open", 1, 0, 0, 0, 0)
    # The rule asks for the experts of the field's own organisation.
    assert {str(asked) for asked in experts.asked} == {str(organisation[0])}


def test_a_field_final_under_the_waiver_stays_final_until_an_expert_answers(
    scene: VoteScene, experts: FakeExperts
) -> None:
    # Everyone takes the batch first, since a batch whose fields are all Final takes nobody.
    voters = _voters(scene, 4)
    late, expert = scene.annotator(), scene.annotator(AssignmentKind.REVIEW)
    scene.flag(scene.annotator())
    _answer(scene, voters)
    experts.grant(Role.EXPERT, _next_arrival(scene))

    _answer(scene, [late], value=1)
    kept = _row(scene)
    _answer(scene, [expert], value=1)

    # Her answer and the late one lead the four by too little: 4.862393 against 5.545176.
    assert kept == ("Final", 0, 1, 0, 0, 0)
    assert _row(scene) == ("Open", 2, 0, 0, 0, 0)


def test_a_grant_whose_record_arrives_after_the_answers_changes_none_of_their_waivers(
    scene: VoteScene, experts: FakeExperts
) -> None:
    # The grant's first instant precedes every answer, and its record lands after the fourth,
    # so only the fifth answer finds an expert on hand (D-947, D-1091).
    voters = _voters(scene, 4)
    late = scene.annotator()
    scene.flag(scene.annotator())
    _answer(scene, voters)
    waived = _row(scene)
    experts.grant(Role.EXPERT, START, arrived=_between_arrivals(scene))

    _answer(scene, [late])

    assert waived == ("Final", 0, 1, 0, 0, 0)
    assert _row(scene) == waived


# A blank (D-277).


@pytest.mark.parametrize(("blanks", "row"), [(4, ("Open", 1)), (5, ("Final", 0))])
def test_blanks_need_their_own_points_with_no_detector_run_recorded(
    scene: VoteScene, blanks: int, row: tuple[object, ...]
) -> None:
    scene.term_blank_and_animal()

    _answer(scene, _voters(scene, blanks))

    assert _row(scene)[:2] == row


def test_a_detection_holds_a_blank_for_an_expert_whom_the_organisation_lacks(
    scene: VoteScene,
) -> None:
    scene.term_blank_and_animal()
    _detect(scene)

    _answer(scene, _voters(scene, 5))

    assert _row(scene) == ("Open", 1, 0, 0, 0, 1)


@pytest.mark.parametrize("kind", [BoxKind.PLACED, BoxKind.FILLED])
def test_a_box_that_no_detector_made_leaves_a_blank_undisputed(
    scene: VoteScene, kind: BoxKind
) -> None:
    # Only the detector's box disputes a blank (D-277, UC-37 step 1).
    scene.term_blank_and_animal()
    _box(scene, kind, START)

    _answer(scene, _voters(scene, 5))

    assert _row(scene) == ("Final", 0, 0, 0, 0, 0)


def test_an_animal_answer_after_a_final_blank_disputes_it(scene: VoteScene) -> None:
    scene.term_blank_and_animal()
    voters, late = _voters(scene, 5), scene.annotator()
    _answer(scene, voters)

    _answer(scene, [late], value=1)

    assert _row(scene) == ("Final", 0, 0, 0, 1, 1)


def test_a_detection_that_arrives_after_a_final_blank_leaves_it_final_and_disputed(
    scene: VoteScene,
) -> None:
    scene.term_blank_and_animal()
    voters, late = _voters(scene, 5), scene.annotator()
    _answer(scene, voters)
    _detect(scene, arrived=_between_arrivals(scene))

    _answer(scene, [late], value=1)

    assert _row(scene) == ("Final", 0, 0, 0, 1, 1)


# The reaction and the order of the records.


def test_the_judge_names_its_rule_its_queue_its_freeing_and_its_reader_of_the_experts(
    scene: VoteScene, experts: FakeExperts
) -> None:
    judged = FieldJudge.over(AnswerHandler, answered_field, scene.world.own, experts=experts)

    # A file kept by a release with another queue replays every record once, by this name.
    assert judged.reaction.endswith(
        " judged by pacha.annotation.consensus.field_states.FieldJudge"
        " matching by pacha.annotation.matched_tracks.MatchedTracks"
        " boxing by pacha.annotation.voted_boxes.VotedBoxes"
        " queued by pacha.annotation.consensus.review_queue.ReviewQueue"
        " corrected by pacha.annotation.consensus.corrections.CorrectionQueue"
        " freeing by pacha.annotation.batch_recount.CompleteSequences"
        " completing by pacha.annotation.emptied.EmptiedAssignments"
        " noting by pacha.annotation.reopenings.Reopenings"
        " and pacha.annotation.exchange_notes.ExchangeNotes"
        " marking by pacha.annotation.consensus.named_individuals.NamedIndividuals"
        " entering by pacha.annotation.consensus.new_individuals.NewIndividuals"
        " checking by pacha.annotation.experts_check.ExpertsChecks"
        " with pacha.annotation.consensus.judgement.judge over answered_field"
        " with tests.support.consensus.FakeExperts"
    )


def test_any_order_of_receiving_the_records_gives_the_same_waiver(
    tmp_path: Path, experts: FakeExperts
) -> None:
    # The batch asks two fields that the founding gives, so a replay rebuilds every row that the
    # rule reads (tests/integration/annotation/test_field_state_records.py).
    with PartitionWorld.open(tmp_path / "world", experts=experts) as world:
        batch = FoundedBatch.found(world)
        voters = [batch.take() for _ in range(6)]
        batch.arrive_waiting()
        for voter in voters[:4]:
            batch.answer(voter, "Animal", "Camina")
        batch.flag(voters[4], "Camina")
        batch.arrive_waiting()
        experts.grant(Role.EXPERT, START + dt.timedelta(minutes=world.minutes + 1))
        batch.answer(voters[5], "Persona", "Camina")
        batch.arrive_waiting()
        states = batch.states()
        history = world.history.arrivals
        records = [history[key].record for key in sorted(history)]

        check_every_landing(tmp_path, records, world)

    # The observation type became Final under the waiver and stays Final after the expert joined.
    assert states[0] == ("Final", 4.158882)
