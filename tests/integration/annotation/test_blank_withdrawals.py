"""What a blank ends and what disputes it, in the vote and the calibration (D-241, D-978)."""

import datetime as dt
from pathlib import Path

import pytest

from pacha.annotation.calibration_effect import ArrivalsSince
from pacha.annotation.checked_answers import CheckedAnswers
from pacha.annotation.defaults import DEFAULT_RULE
from pacha.annotation.sequence_fields import field_identifier
from pacha.shared_kernel.dtos import Answer
from pacha.shared_kernel.enumerations import AnswerKind, AnswerState, FieldState, ReviewReason
from pacha.shared_kernel.identifiers import TrackId
from tests.support.annotation import PartitionWorld
from tests.support.consensus import FakeExperts, Voter
from tests.support.whole_answers import MINUTE, QUEUE, AnsweredSequence, CountVote, written

_DISPUTED = (ReviewReason.DISPUTED_BLANK.value, 1)
_WAITING_TRACKS = (
    "SELECT q.reason FROM review_queue_entry q JOIN field_of_a_sequence s"
    " ON s.id = q.field_of_a_sequence WHERE s.track IS NOT NULL AND q.waiting = 1"
)


@pytest.mark.parametrize("fifth", [("Animal", "Vacía"), ("Vacía",)])
def test_a_blank_is_no_fifth_answer_on_the_animal(tmp_path: Path, fifth: tuple[str, ...]) -> None:
    with PartitionWorld.open(tmp_path) as world:
        sequence = AnsweredSequence(world, tmp_path)
        people = [sequence.batch.take() for _ in range(DEFAULT_RULE.answers_before_experts)]
        for voter, kind in zip(people, ("Animal", "Persona", "Animal", "Persona"), strict=False):
            sequence.save(voter, kind)
        for kind in fifth:
            sequence.save(people[-1], kind)

        sequence.batch.arrive_waiting()

        assert world.rows(_WAITING_TRACKS) == []


def test_a_blank_bears_on_an_animal_only_for_a_person_who_answered_it(tmp_path: Path) -> None:
    with PartitionWorld.open(tmp_path) as world:
        sequence = AnsweredSequence(world, tmp_path)
        first, second = sequence.batch.take(), sequence.batch.take()
        sequence.save(first, "Animal")
        for voter in (first, second):
            sequence.save(voter, "Vacía")

        sequence.batch.arrive_waiting()

        answers = sequence.evidence(sequence.batch.track).answers
        assert [(each.author, each.withdraws) for each in answers] == [
            (first.person, False),
            (first.person, True),
        ]


def test_her_blank_ends_her_count_in_a_batch_that_asks_no_type(tmp_path: Path) -> None:
    with PartitionWorld.open(tmp_path) as world:
        votes = CountVote(world)
        answers, voter = votes.scene.answers, votes.scene.first
        votes.save(voter, {answers.track: votes.named(answers.values[0], "2")})
        votes.blank(voter)

        votes.scene.arrive_written()

        assert votes.evidence().current_answers() == []


def test_an_animal_that_arrives_after_her_newer_blank_changes_nothing(tmp_path: Path) -> None:
    with PartitionWorld.open(tmp_path) as world:
        sequence = AnsweredSequence(world, tmp_path)
        first, second = sequence.batch.take(), sequence.batch.take()
        sequence.save(first, "Vacía")
        sequence.batch.arrive_waiting()
        landed = len(written(world))
        sequence.save(second, "Animal")
        before_her_blank = len(written(world))
        sequence.save(second, "Vacía")
        answers = written(world)
        # Her blank has the earlier stamps, as when it left from another computer.
        older, newer = answers[landed:before_her_blank], answers[before_her_blank:]

        world.receive([*newer, *older], range(len(newer) + len(older)))

        track = sequence.evidence(sequence.batch.track).judged()
        assert track.state is FieldState.UNANNOTATED
        assert _DISPUTED not in world.rows(QUEUE)


def test_a_preview_without_her_blank_gives_her_animal_back(tmp_path: Path) -> None:
    with PartitionWorld.open(tmp_path) as world:
        sequence = AnsweredSequence(world, tmp_path)
        voter = sequence.batch.take()
        sequence.save(voter, "Animal")
        animals = sequence.answers_of(voter)
        sequence.save(voter, "Vacía")
        sequence.batch.arrive_waiting()
        blank, track = sequence.answers_of(voter) - animals, sequence.batch.track

        with_it = sequence.evidence(track).judged()
        without_it = sequence.evidence(track, blank).judged()

        assert with_it.state is FieldState.UNANNOTATED
        assert without_it.state is FieldState.OPEN


@pytest.mark.parametrize(
    ("hers", "experts"),
    [
        # Her blank took the place of her animal, which the experts confirm.
        (("Animal", "Vacía"), "Animal"),
        # Her animal took the place of her blank, which the experts confirm.
        (("Vacía", "Animal"), "Vacía"),
    ],
)
def test_the_calibration_scores_no_answer_that_her_newer_one_replaced(
    tmp_path: Path, hers: tuple[str, str], experts: str
) -> None:
    with PartitionWorld.open(tmp_path) as world:
        sequence = AnsweredSequence(world, tmp_path)
        voter = sequence.batch.take()
        checking = [sequence.take_as_expert() for _ in range(3)]
        for kind in hers:
            sequence.save(voter, kind)
        for expert in checking:
            sequence.save(expert, experts)
        sequence.batch.arrive_waiting()

        learned = CheckedAnswers(world.own.connection).learn(sequence.organisation, DEFAULT_RULE)

        kinds = sequence.batch.kinds[0]
        taught = [(each.person, kinds) in learned.records for each in (voter, *checking)]
        assert taught == [False, True, True, True]


def test_the_arrivals_since_count_an_animal_that_disputes_a_blank_once(tmp_path: Path) -> None:
    with PartitionWorld.open(tmp_path) as world:
        sequence = AnsweredSequence(world, tmp_path)
        voter, experts = sequence.batch.take(), [sequence.take_as_expert() for _ in range(2)]
        before = world.clock.now() - dt.timedelta(days=1)
        sequence.save(voter, "Vacía")
        for expert in experts:
            sequence.save(expert, "Animal")
        sequence.batch.arrive_waiting()

        arrived = ArrivalsSince(world.own.connection).summary(sequence.organisation, before)

        # The experts' answers on the animal's type also answer the blank, and hers is the one left.
        assert (arrived.expert_confirmed_fields, arrived.other_answers) == (3, 1)


def _save(sequence: AnsweredSequence, voter: Voter, *saves: dict[TrackId, str | None]) -> None:
    for kinds in saves:
        sequence.save_tracks(voter, kinds)


@pytest.mark.parametrize(
    ("saves", "disputed"),
    [
        # A person beside an animal reports the animal, and «not visible» still saw one.
        ([("Persona", "Animal")], True),
        ([("Animal", "Persona")], True),
        ([(None,)], True),
        # A track that shows nothing agrees with the blank, unless another track shows an animal.
        ([("Vacía",)], False),
        ([("Vacía", "Animal")], True),
        ([("Animal",), ("Vacía",)], False),
    ],
)
def test_what_she_saw_on_all_her_tracks_tells_whether_she_disputes_a_blank(
    tmp_path: Path, saves: list[tuple[str | None, ...]], *, disputed: bool
) -> None:
    with PartitionWorld.open(tmp_path) as world:
        sequence = AnsweredSequence(world, tmp_path)
        tracks = (sequence.batch.track, sequence.another_track())
        first, second = sequence.batch.take(), sequence.batch.take()
        sequence.save(first, "Vacía")
        _save(sequence, second, *(dict(zip(tracks, kinds, strict=False)) for kinds in saves))

        sequence.batch.arrive_waiting()

        assert (_DISPUTED in world.rows(QUEUE)) is disputed
        # Tracks that all show nothing agree with the blank, and she then answers nothing beside it.
        reporting = {each.author for each in sequence.evidence().current_answers()}
        assert (second.person in reporting) is disputed


def test_an_animal_outlasts_her_save_on_another_track_and_the_saves_of_others(
    tmp_path: Path,
) -> None:
    with PartitionWorld.open(tmp_path) as world:
        sequence = AnsweredSequence(world, tmp_path)
        track, other = sequence.batch.track, sequence.another_track()
        first, second, third = (sequence.batch.take() for _ in range(3))
        sequence.save_tracks(first, {track: "Animal"})
        sequence.save_tracks(second, {track: "Vacía"})
        sequence.save_tracks(first, {other: "Vacía"})
        sequence.save(third, "Vacía")

        sequence.batch.arrive_waiting()

        # The first person still reports the animal of her first save, so the blank of the third
        # waits for an expert (D-277).
        assert sequence.evidence().judged().history.disputed is not None


def test_an_animal_on_the_whole_sequence_ends_none_of_her_answers_on_the_track(
    tmp_path: Path,
) -> None:
    with PartitionWorld.open(tmp_path) as world:
        sequence = AnsweredSequence(world, tmp_path)
        # An expert answers the blank itself once it is Final, as five annotators make it.
        for _ in range(5):
            sequence.save(sequence.batch.take(), "Vacía")
        expert = sequence.take_as_expert()
        sequence.save(expert, "Animal")
        sequence.batch.arrive_waiting()
        kind, values = sequence.batch.kinds
        animal = Answer(
            kind=AnswerKind.VALUE,
            value=str(values["Animal"]),
            rank=None,
            count=None,
            comment=None,
            tracks=(),
        )

        world.clock.advance(MINUTE)
        world.service.record_answer(
            expert.person, field_identifier(sequence.batch.sequence, kind, None), animal
        )
        sequence.batch.arrive_waiting()

        # A blank alone covers the animals of the sequence (D-241).
        given = sequence.evidence(track=sequence.batch.track).current_answers()
        assert [each.author for each in given] == [expert.person]


def test_a_track_that_shows_nothing_ends_no_answer_on_another_track(tmp_path: Path) -> None:
    with PartitionWorld.open(tmp_path) as world:
        sequence = AnsweredSequence(world, tmp_path)
        voter, track, other = sequence.batch.take(), sequence.batch.track, sequence.another_track()
        _save(sequence, voter, {track: "Animal", other: "Animal"}, {track: "Vacía"})

        sequence.batch.arrive_waiting()

        kept = world.rows(
            "SELECT DISTINCT a.state FROM answer a JOIN observation o ON o.id = a.id"
            " JOIN field_of_a_sequence s ON s.id = o.field_of_a_sequence WHERE s.track = ?",
            str(other),
        )
        saved = world.service.get_current_answer(voter.person, sequence.batch.sequence)
        assert kept == [(AnswerState.CURRENT.value,)]
        assert saved is not None
        assert (saved.blank, {each.track for each in saved.track_answers}) == (
            False,
            {track, other},
        )


def test_each_save_reports_once_under_the_first_of_its_answers_to_arrive(tmp_path: Path) -> None:
    with PartitionWorld.open(tmp_path) as world:
        sequence = AnsweredSequence(world, tmp_path)
        first, second = sequence.batch.take(), sequence.batch.take()
        sequence.save(first, "Vacía")
        for _ in range(2):
            sequence.save(second, "Animal")

        sequence.batch.arrive_waiting()

        arrivals = world.rows(
            "SELECT MIN(o.arrived_at) FROM observation o JOIN answer a ON a.id = o.id"
            " WHERE a.classified_by = ? GROUP BY o.classification_timestamp ORDER BY 1",
            str(second.person),
        )
        reports = [each for each in sequence.evidence().answers if each.author == second.person]
        assert [each.arrival.stamp for each in reports] == [
            dt.datetime.fromisoformat(str(arrived)) for (arrived,) in arrivals
        ]


@pytest.mark.parametrize(
    ("kinds", "whole"),
    [
        # The fifth answer to the blank's own field is a report of a person on the track.
        (("Vacía", "Persona", "Vacía", "Vehículo", "Persona"), True),
        # The sixth withdraws her animal, after five answers that disagree.
        (("Animal", "Persona", "Animal", "Persona", "Vehículo", "Animal", "Vacía"), False),
    ],
)
def test_an_organisation_without_experts_waits_for_none_over_a_blank(
    tmp_path: Path, kinds: tuple[str, ...], *, whole: bool
) -> None:
    waits = []
    # A computer that does not know the experts waives nothing, which shows that the scene waits.
    for place, experts in enumerate((None, FakeExperts())):
        folder = tmp_path / str(place)
        folder.mkdir()
        with PartitionWorld.open(folder, experts=experts) as world:
            sequence = AnsweredSequence(world, folder)
            people = [sequence.batch.take() for _ in kinds[:6]]
            for voter, kind in zip((*people, people[-1]), kinds, strict=False):
                sequence.save(voter, kind)

            sequence.batch.arrive_waiting()

            waits.append(
                world.rows(
                    "SELECT s.track IS NULL FROM review_queue_entry q JOIN field_of_a_sequence s"
                    " ON s.id = q.field_of_a_sequence WHERE q.reason = ? AND q.waiting = 1",
                    ReviewReason.ANSWERS_DISAGREE.value,
                )
            )
    assert waits == [[(int(whole),)], []]
