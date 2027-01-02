"""A count raised by hand, from the save to the vote and the calibration (UC-02 E5, D-693)."""

from collections.abc import Callable, Sequence
from pathlib import Path

import pytest
from hypothesis import given, settings
from hypothesis import strategies as st

from pacha.annotation.checked_answers import expert_confirms
from pacha.shared_kernel.dtos import RaisedCount
from pacha.shared_kernel.enumerations import AssignmentKind, FieldState
from pacha.shared_kernel.errors import InvalidInputError
from pacha.shared_kernel.identifiers import ObservationId
from tests.support.annotation import PartitionWorld
from tests.support.answers import unseen
from tests.support.whole_answers import BLANK, AnsweredSequence, CountVote, written


@pytest.mark.parametrize(
    ("counts", "state"),
    [
        # One animal is boxed, so each of these counts is raised, and a tenth of 42 is 4.2.
        (("40", "42", "46"), (FieldState.FINAL.value, 42.0)),
        (("37", "42", "47"), (FieldState.OPEN.value, None)),
    ],
)
def test_raised_counts_agree_within_a_tenth_of_the_median(
    tmp_path: Path, counts: tuple[str, ...], state: tuple[object, object]
) -> None:
    with PartitionWorld.open(tmp_path) as world:
        votes = CountVote(world)
        for count in counts:
            votes.scene.answer(votes.scene.annotator(), count=count)

        votes.scene.arrive_written()

        assert votes.state() == state


def test_a_count_taken_from_the_tracks_must_match_exactly(tmp_path: Path) -> None:
    with PartitionWorld.open(tmp_path) as world:
        votes = CountVote(world)
        answers = votes.scene.answers
        # Two animals of one species are boxed, so the count 2 comes from the tracks and 3 does not.
        other = answers.add_track()
        for count in ("2", "2", "3"):
            voter = votes.scene.annotator()
            named = votes.named(answers.values[0], count)
            saved = votes.save(voter, {answers.track: named, other: named})
            raised = RaisedCount(species=str(answers.values[0]), count=3)
            assert saved.raised_counts == ((raised,) if count == "3" else ())
        # A person who cannot count the animals changes nobody's sign.
        species, _ = votes.named(answers.values[0], "2")
        votes.save(votes.scene.annotator(), {answers.track: (species, unseen(answers.number))})

        votes.scene.arrive_written()

        signs = {(each.number, each.raised_by_hand) for each in votes.evidence().answers}
        assert signs == {(2.0, False), (3.0, True), (None, False)}


def test_a_raise_that_every_animal_of_its_species_repeats_is_saved_and_read_back(
    tmp_path: Path,
) -> None:
    with PartitionWorld.open(tmp_path) as world:
        votes = CountVote(world)
        answers, voter = votes.scene.answers, votes.scene.first
        raised = (RaisedCount(species=str(answers.values[0]), count=7),)
        answer = answers.answer_tracks({answers.track: votes.named(answers.values[0], "7")})

        votes.scene.record(voter, answer.model_copy(update={"raised_counts": raised}))

        assert votes.saved(voter).raised_counts == raised


@pytest.mark.parametrize(
    ("second_animal", "raised"),
    [
        pytest.param((0, "1"), {0: 7}, id="one of its two animals holds another count"),
        pytest.param((0, "7"), {1: 7}, id="its species has no animal"),
        # The save would keep her 7 and lose her 5 without a word.
        pytest.param((1, "1"), {0: 7, 1: 5}, id="only the other raised count stands"),
    ],
)
def test_a_raise_that_the_animals_do_not_repeat_is_refused(
    tmp_path: Path, second_animal: tuple[int, str], raised: dict[int, int]
) -> None:
    with PartitionWorld.open(tmp_path) as world:
        votes = CountVote(world)
        answers, before = votes.scene.answers, len(written(world))
        species, count = second_animal
        tracks = {
            answers.track: votes.named(answers.values[0], "7"),
            answers.add_track(): votes.named(answers.values[species], count),
        }
        raises = tuple(
            RaisedCount(species=str(answers.values[place]), count=number)
            for place, number in raised.items()
        )
        answer = answers.answer_tracks(tracks).model_copy(update={"raised_counts": raises})

        with pytest.raises(InvalidInputError, match="raised count"):
            votes.scene.record(votes.scene.first, answer)

        assert len(written(world)) == before


def test_the_species_that_she_named_last_tells_which_animals_her_count_covers(
    tmp_path: Path,
) -> None:
    with PartitionWorld.open(tmp_path) as world:
        votes = CountVote(world)
        answers, voter = votes.scene.answers, votes.scene.first
        first, other = answers.values[0], answers.add_track()
        for second_species in reversed(answers.values):
            tracks = {
                answers.track: votes.named(first, "2"),
                other: votes.named(second_species, "2"),
            }
            votes.save(voter, tracks)

        votes.scene.arrive_written()

        # She first named two species, which makes the count 2 a raised one, and then one species.
        assert [each.raised_by_hand for each in votes.evidence().current_answers()] == [False]


def test_her_older_species_changes_no_count_when_it_arrives_last(tmp_path: Path) -> None:
    with PartitionWorld.open(tmp_path) as world:
        votes = CountVote(world)
        answers, voter = votes.scene.answers, votes.scene.first
        first, second = answers.values
        other = answers.add_track()
        votes.save(voter, {answers.track: votes.named(first, "2"), other: votes.named(second, "2")})
        older = votes.scene.unarrived()
        votes.save(voter, {answers.track: votes.named(first, "2"), other: votes.named(first, "2")})
        newer = [each for each in votes.scene.unarrived() if each not in older]

        votes.scene.arrive(newer)
        votes.scene.arrive(older)

        assert [each.raised_by_hand for each in votes.evidence().current_answers()] == [False]
        # The calibration reads the two saves in the same order, so her 2 is exact there as well,
        # and only a raised count may be right beside a Final 3.
        votes.confirm("3")
        assert votes.right(voter) == 0


def test_two_species_in_one_sequence_each_keep_the_count_of_their_own_animals(
    tmp_path: Path,
) -> None:
    with PartitionWorld.open(tmp_path) as world:
        votes = CountVote(world)
        answers = votes.scene.answers
        first, second = answers.values
        pair = (answers.add_track(), answers.add_track())
        tracks = dict.fromkeys(pair, votes.named(second, "2"))

        votes.save(votes.scene.first, {answers.track: votes.named(first, "2"), **tracks})
        votes.scene.arrive_written()

        # One animal of the first species makes its 2 a raise, and two of the second make none.
        raised = [
            given.raised_by_hand
            for track in (answers.track, *pair)
            for given in votes.evidence(track=track).answers
        ]
        assert raised == [True, False, False]


def test_nobody_raises_a_number_that_counts_no_animals(tmp_path: Path) -> None:
    with PartitionWorld.open(tmp_path) as world:
        votes = CountVote(world)
        voter = votes.scene.first
        votes.scene.answer(voter, count="43")
        votes.confirm("42")
        raised, right = [votes.evidence().answers[0].raised_by_hand], [votes.right(voter)]

        # A number such as a temperature has no column of Camtrap DP.
        with world.by_hand() as rows:
            rows.execute(
                "UPDATE observation_field SET camtrap_column = NULL WHERE id = ?",
                (str(votes.scene.answers.number),),
            )

        raised.append(votes.evidence().answers[0].raised_by_hand)
        right.append(votes.right(voter))
        # Her 43 lies within a tenth of 42, which only a raised count may.
        assert (raised, right) == ([True, False], [1, 0])


def test_a_blank_ends_the_species_that_she_named_before_it(tmp_path: Path) -> None:
    with PartitionWorld.open(tmp_path) as world:
        votes = CountVote(world)
        answers, voter = votes.scene.answers, votes.scene.first
        species = answers.values[0]
        alone = {answers.track: votes.named(species, "2")}
        votes.save(voter, {**alone, answers.add_track(): votes.named(species, "2")})
        votes.blank(voter)

        saved = votes.save(voter, alone)
        votes.scene.arrive_written()

        # The screen and the judge both read one animal, so both read her 2 as raised.
        raised = [each.raised_by_hand for each in votes.evidence().current_answers()]
        assert (saved.raised_counts, raised) == (
            (RaisedCount(species=str(species), count=2),),
            [True],
        )


@pytest.mark.parametrize(
    "end", ["does not count", "waits", "is left out", "gives way to not visible"]
)
def test_only_a_species_answer_in_force_names_an_animal(tmp_path: Path, end: str) -> None:
    with PartitionWorld.open(tmp_path) as world:
        votes = CountVote(world)
        answers, voter = votes.scene.answers, votes.scene.first
        other, named = answers.add_track(), votes.named(answers.values[0], "2")
        votes.save(voter, {answers.track: named, other: named})
        votes.scene.arrive_written()
        read = [each.raised_by_hand for each in votes.evidence().current_answers()]
        species, left_out = votes.species_answer(voter, other), frozenset[ObservationId]()

        if end == "does not count":
            with world.by_hand() as rows:
                rows.execute("UPDATE answer SET counted = 0 WHERE id = ?", (str(species),))
        elif end == "waits":
            with world.by_hand() as rows:
                rows.execute(
                    "UPDATE observation SET arrived_at = NULL WHERE id = ?", (str(species),)
                )
        elif end == "is left out":
            left_out = frozenset({species})
        else:
            votes.save(voter, {other: (unseen(answers.listed), named[1])})
            votes.scene.arrive_written()

        # Her 2 covered two animals, and it covers one once nothing names the other's species.
        ended = votes.evidence(without=left_out).current_answers()
        assert (read, [each.raised_by_hand for each in ended]) == ([False], [True])


def test_a_species_that_arrives_after_its_count_shows_that_the_count_was_raised(
    tmp_path: Path,
) -> None:
    with PartitionWorld.open(tmp_path) as world:
        votes = CountVote(world)
        for count in ("40", "42", "43"):
            votes.scene.answer(votes.scene.annotator(), count=count)
        late = [
            each
            for each in votes.scene.unarrived()
            if each.body.get("field") == str(votes.scene.answers.listed)
        ]
        votes.scene.arrive([each for each in votes.scene.unarrived() if each not in late])
        alone = votes.state()

        votes.scene.arrive(late)

        assert (alone[0], votes.state()) == (
            FieldState.OPEN.value,
            (FieldState.FINAL.value, 42.0),
        )


@pytest.mark.parametrize(
    ("count", "final", "right"),
    [
        ("43", "42", 1),
        # A tenth of 42 is 4.2, so the tenth accepts 46, which one animal would not.
        ("46", "42", 1),
        ("47", "42", 0),
        # A tenth of 2 is less than one animal, and the tolerance never is.
        ("3", "2", 1),
        # A count of 2 on one animal is the smallest that a person can raise, here the largest count
        # that the organisation holds.
        ("2", "1", 1),
        # Her one animal gives the count 1, so nothing tolerates its distance from 2.
        ("1", "2", 0),
    ],
)
def test_the_calibration_reads_a_raised_count_as_the_vote_does(
    tmp_path: Path, count: str, final: str, right: int
) -> None:
    with PartitionWorld.open(tmp_path) as world:
        votes = CountVote(world)
        checked = votes.scene.annotator()
        votes.scene.answer(checked, count=count)

        votes.confirm(final)

        assert votes.right(checked) == right


def test_the_calibration_counts_the_animals_of_one_sequence_alone(tmp_path: Path) -> None:
    with PartitionWorld.open(tmp_path) as world:
        votes = CountVote(world)
        answers, voter = votes.scene.answers, votes.scene.annotator()
        elsewhere = answers.offer.sequences[1]
        track = answers.add_track(sequence=elsewhere)
        named = votes.named(answers.values[0], "2")
        world.service.record_sequence_answers(
            voter.person,
            voter.assignment,
            elsewhere,
            answers.answer_tracks({track: named}, sequence=elsewhere),
        )
        votes.save(voter, {answers.track: named})

        votes.confirm("3")

        # Each sequence shows one animal, so her 2 is raised and lies within one animal of 3.
        assert votes.right(voter) == 1


@pytest.mark.parametrize("count", ["43", "46"])
def test_a_raised_count_of_an_expert_within_the_tolerance_confirms_the_final_count(
    tmp_path: Path, count: str
) -> None:
    with PartitionWorld.open(tmp_path) as world:
        votes = CountVote(world)
        expert = votes.scene.annotator(AssignmentKind.REVIEW)
        annotators = [votes.scene.annotator() for _ in range(3)]
        for voter in annotators:
            votes.scene.answer(voter, count="42")
        votes.scene.arrive_written()
        votes.scene.answer(expert, count=count)
        votes.scene.arrive_written()

        evidence = votes.evidence()

        judgement = evidence.judged()
        assert judgement.final_number == 42.0
        assert expert_confirms(evidence, judgement, ())
        # The calibration checks the annotators against a count that an expert confirmed.
        assert votes.right(annotators[0]) == 1


type _Save = tuple[int, tuple[int, int, str] | None]
"""Who saves, and the place of an animal, of its species and its count, or None for a blank."""


def _read_after(
    folder: Path, saves: list[_Save], order: Callable[[int], Sequence[int]]
) -> tuple[object, ...]:
    # Read every row and count of a world where the records of the saves arrived in some order.
    with PartitionWorld.open(folder) as world:
        sequence = AnsweredSequence.counting(world, folder)
        tracks = (sequence.batch.track, sequence.another_track())
        people = [sequence.batch.take() for _ in range(2)]
        sequence.batch.arrive_waiting()
        landed = len(written(world))
        for person, named in saves:
            if named is None:
                sequence.save(people[person], BLANK)
            else:
                sequence.save_counted(people[person], tracks[named[0]], named[1], named[2])
        records = written(world)[landed:]
        world.receive(records, order(len(records)))
        return sequence.rows(people), sequence.counts(people, tracks)


@settings(max_examples=10, deadline=None)
@given(data=st.data())
def test_every_order_of_arrival_reads_the_counts_alike(
    tmp_path_factory: pytest.TempPathFactory, data: st.DataObject
) -> None:
    # Each save is a blank, or names one of two animals, its species and its count.
    animal = st.tuples(st.integers(0, 1), st.integers(0, 1), st.sampled_from(["1", "2", "3"]))
    saves = data.draw(
        st.lists(st.tuples(st.integers(0, 1), st.none() | animal), min_size=2, max_size=4)
    )
    read = [
        _read_after(tmp_path_factory.mktemp("order"), saves, order)
        for order in (range, lambda count: data.draw(st.permutations(range(count))))
    ]

    assert read[0] == read[1]
