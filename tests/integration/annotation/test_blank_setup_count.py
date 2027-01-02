"""A blank and a camera setup mark, from the save to the rows of every computer."""

import datetime as dt
import itertools
import uuid
from pathlib import Path

import pytest
from hypothesis import given, settings
from hypothesis import strategies as st

from pacha.annotation.defaults import DEFAULT_RULE
from pacha.annotation.domain import Answer
from pacha.shared_kernel.dtos import AnswerCounts
from pacha.shared_kernel.enumerations import FieldState, ReviewReason
from pacha.shared_kernel.errors import InvalidInputError
from pacha.shared_kernel.identifiers import SequenceId
from tests.support.annotation import PartitionWorld
from tests.support.answers import AnswerScene, blank_answer
from tests.support.consensus import open_track
from tests.support.whole_answers import MINUTE, QUEUE, AnsweredSequence, written


@pytest.mark.parametrize("setup", [True, False])
def test_a_blank_is_one_answer_without_a_track_and_reads_back(
    tmp_path: Path, *, setup: bool
) -> None:
    with PartitionWorld.open(tmp_path) as world:
        sequence = AnsweredSequence(world, tmp_path)
        voter = sequence.batch.take()

        blank = blank_answer(sequence.batch.sequence, setup=setup)
        sequence.record(voter, blank.model_copy(update={"comment": "Solo viento"}))

        (answer,) = [each for each in written(world) if each.type == "Answer"]
        seconds = int(blank.time_on_screen.total_seconds())
        assert (answer.body["comment"], answer.body["time_taken"]) == (
            "Solo viento",
            seconds * 1_000_000,
        )
        assert (answer.body["track"], answer.body["values"]) == (
            None,
            [str(sequence.batch.kinds[1]["Vacía"])],
        )
        saved = world.service.get_current_answer(voter.person, sequence.batch.sequence)
        assert saved is not None
        assert (saved.blank, saved.marked_camera_setup, saved.track_answers) == (True, setup, ())
        assert saved.comment == "Solo viento"
        counts = world.service.get_answer_counts(voter.person, voter.assignment)
        assert counts == AnswerCounts(answered=0, flagged=0, blank=1)


def test_the_field_of_a_blank_is_recorded_once(tmp_path: Path) -> None:
    with PartitionWorld.open(tmp_path) as world:
        sequence = AnsweredSequence(world, tmp_path)

        for _ in range(2):
            sequence.save(sequence.batch.take(), "Vacía")

        created = [each for each in written(world) if each.type == "FieldOfASequence"]
        assert len([each for each in created if each.body["track"] is None]) == 1


def test_a_later_version_of_an_answer_keeps_its_setup_mark(tmp_path: Path) -> None:
    with PartitionWorld.open(tmp_path) as world:
        sequence = AnsweredSequence(world, tmp_path)
        voter = sequence.batch.take()
        sequence.save(voter, "Animal", setup=True)

        world.service.mark_time_estimated(
            voter.person, sequence.batch.sequence, sequence.batch.kinds[0]
        )

        version = written(world)[-1]
        assert (version.type, version.body["marked_camera_setup"]) == ("Answer", True)


def test_a_blank_with_an_animal_and_a_mark_on_no_answer_are_refused(tmp_path: Path) -> None:
    with PartitionWorld.open(tmp_path) as world:
        scene = AnswerScene.take(world)
        before = len(written(world))
        with_animal = scene.answer().model_copy(update={"blank": True})
        alone = blank_answer(scene.sequence, setup=True).model_copy(update={"blank": False})

        for answer in (with_animal, alone):
            with pytest.raises(InvalidInputError):
                scene.record(answer)

        assert len(written(world)) == before


@pytest.mark.parametrize("arrives", [True, False])
def test_what_she_saved_last_holds_whether_or_not_it_arrived(
    tmp_path: Path, *, arrives: bool
) -> None:
    with PartitionWorld.open(tmp_path) as world:
        sequence = AnsweredSequence(world, tmp_path)
        voter = sequence.batch.take()
        read = []
        for kind, setup in (("Animal", True), ("Vacía", False), ("Animal", False)):
            sequence.save(voter, kind, setup=setup)
            if arrives:
                sequence.batch.arrive_waiting()
            saved = world.service.get_current_answer(voter.person, sequence.batch.sequence)
            assert saved is not None
            counts = world.service.get_answer_counts(voter.person, voter.assignment)
            read.append(
                (saved.blank, saved.marked_camera_setup, len(saved.track_answers), counts.blank)
            )

        assert read == [(False, True, 1, 0), (True, False, 0, 1), (False, False, 1, 0)]


def test_only_what_she_saved_after_her_last_waiting_blank_reads_back(tmp_path: Path) -> None:
    with PartitionWorld.open(tmp_path) as world:
        sequence = AnsweredSequence(world, tmp_path)
        voter = sequence.batch.take()
        ended, stays = sequence.batch.track, open_track(world, sequence.batch.sequence)

        for track in (ended, stays):
            sequence.save(voter, "Vacía")
            sequence.save_tracks(voter, {track: "Animal"})

        saved = world.service.get_current_answer(voter.person, sequence.batch.sequence)
        assert saved is not None
        assert [each.track for each in saved.track_answers] == [stays]


def test_an_answer_written_before_the_mark_existed_says_nothing_of_it(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    # An earlier version saved the same answer and had no step that adds the mark.
    def as_before(answer: Answer, **_: bool) -> Answer:
        return answer

    monkeypatch.setattr(Answer, "of_camera_setup", as_before)
    with PartitionWorld.open(tmp_path) as world:
        sequence = AnsweredSequence(world, tmp_path)
        voter = sequence.batch.take()
        sequence.save(voter, "Animal", setup=True)

        sequence.batch.arrive_waiting()

        answers = [each for each in written(world) if each.type == "Answer"]
        assert all("marked_camera_setup" not in each.body for each in answers)
        saved = world.service.get_current_answer(voter.person, sequence.batch.sequence)
        assert saved is not None
        assert (saved.blank, saved.marked_camera_setup) == (False, False)
        assert world.rows("SELECT DISTINCT marked_camera_setup, counted FROM answer") == [(None, 1)]


@pytest.mark.parametrize(
    ("other", "disputed"), [("Animal", True), ("Persona", False), ("Vacía", False)]
)
def test_an_answer_that_reports_an_animal_sends_a_blank_to_the_blank_sweep(
    tmp_path: Path, other: str, *, disputed: bool
) -> None:
    with PartitionWorld.open(tmp_path) as world:
        sequence = AnsweredSequence(world, tmp_path)
        first, second = sequence.batch.take(), sequence.batch.take()
        sequence.save(first, "Vacía")
        sequence.save(second, other)

        sequence.batch.arrive_waiting()

        waiting = (ReviewReason.DISPUTED_BLANK.value, 1)
        assert (waiting in world.rows(QUEUE)) is disputed


def test_a_disputed_blank_waits_once_and_not_also_as_a_disagreement(tmp_path: Path) -> None:
    with PartitionWorld.open(tmp_path) as world:
        sequence = AnsweredSequence(world, tmp_path)
        # As many people answer as the rule asks before it calls their disagreement unsettled.
        people = [sequence.batch.take() for _ in range(DEFAULT_RULE.answers_before_experts)]
        for voter, kind in zip(people, itertools.cycle(["Vacía", "Animal", "Persona"])):
            sequence.save(voter, kind)

        sequence.batch.arrive_waiting()

        # The blank is the only field of the whole sequence, which names no track.
        assert world.rows(
            "SELECT q.reason, q.waiting FROM review_queue_entry q"
            " JOIN field_of_a_sequence s ON s.id = q.field_of_a_sequence WHERE s.track IS NULL"
        ) == [(ReviewReason.DISPUTED_BLANK.value, 1)]


def test_a_disputed_blank_waits_for_an_expert_also_once_the_sequence_is_final_as_an_animal(
    tmp_path: Path,
) -> None:
    with PartitionWorld.open(tmp_path) as world:
        sequence = AnsweredSequence(world, tmp_path)
        people, expert = [sequence.batch.take() for _ in range(5)], sequence.take_as_expert()
        for voter, kind in zip(people, ("Vacía", *["Animal"] * 4), strict=True):
            sequence.save(voter, kind)
        sequence.batch.arrive_waiting()
        state = world.rows("SELECT state, final_blank FROM field_of_a_sequence WHERE track IS NULL")
        waited = world.rows(QUEUE)

        sequence.save(expert, "Animal")
        sequence.batch.arrive_waiting()

        reason = ReviewReason.DISPUTED_BLANK.value
        assert state == [(FieldState.FINAL.value, 0)]
        assert ((reason, 1) in waited, (reason, 0) in world.rows(QUEUE)) == (True, True)


def test_the_dispute_of_a_blank_reads_the_answers_that_an_act_ends_and_those_counted_later(
    tmp_path: Path,
) -> None:
    with PartitionWorld.open(tmp_path) as world:
        sequence = AnsweredSequence(world, tmp_path)
        first, second = sequence.batch.take(), sequence.batch.take()
        sequence.save(first, "Vacía")
        sequence.save(second, "Animal")
        sequence.batch.arrive_waiting()
        decided_at = world.clock.now() + dt.timedelta(hours=1)

        without = sequence.evidence(without=sequence.answers_of(second))
        with world.by_hand() as rows:
            rows.execute(
                "UPDATE answer SET counted_later_at = ? WHERE classified_by = ?",
                (decided_at.isoformat(), str(second.person)),
            )

        dispute = sequence.evidence().judged().history.disputed
        assert dispute is not None
        assert (without.judged().history.disputed, dispute.since.stamp) == (None, decided_at)


@pytest.mark.parametrize(
    "ended",
    [
        (
            "DELETE FROM observation_values WHERE observation IN"
            " (SELECT id FROM answer WHERE classified_by = ?)"
        ),
        "UPDATE answer SET counted = 0 WHERE classified_by = ?",
    ],
)
def test_an_empty_or_uncounted_answer_disputes_no_blank(tmp_path: Path, ended: str) -> None:
    with PartitionWorld.open(tmp_path) as world:
        sequence = AnsweredSequence(world, tmp_path)
        first, second = sequence.batch.take(), sequence.batch.take()
        sequence.save(first, "Vacía")
        sequence.save(second, "Animal")
        sequence.batch.arrive_waiting()
        disputed = []

        for change in (None, ended):
            if change is not None:
                with world.by_hand() as rows:
                    rows.execute(change, (str(second.person),))
            disputed.append(sequence.evidence().judged().history.disputed is not None)

        assert disputed == [True, False]


@pytest.mark.parametrize(
    "given_alone",
    [
        "UPDATE observation SET number_value = 3 WHERE id = ?",
        "UPDATE observation SET named_individual = id WHERE id = ?",
    ],
    ids=["a count", "an individual"],
)
def test_an_animal_that_she_only_counted_or_named_disputes_a_blank(
    tmp_path: Path, given_alone: str
) -> None:
    with PartitionWorld.open(tmp_path) as world:
        sequence = AnsweredSequence(world, tmp_path)
        first, second = sequence.batch.take(), sequence.batch.take()
        sequence.save(first, "Vacía")
        sequence.save(second, "Animal")
        sequence.batch.arrive_waiting()
        with world.by_hand() as rows:
            for answer in sequence.answers_of(second):
                rows.execute("DELETE FROM observation_values WHERE observation = ?", (str(answer),))
                rows.execute(given_alone, (str(answer),))

        assert sequence.evidence().judged().history.disputed is not None


def test_a_flag_on_an_animal_ends_when_she_saves_a_blank(tmp_path: Path) -> None:
    with PartitionWorld.open(tmp_path) as world:
        sequence = AnsweredSequence(world, tmp_path)
        voter = sequence.batch.take()
        world.clock.advance(MINUTE)
        sequence.batch.flag(voter, next(iter(sequence.batch.behaviours[1])))
        flagged = world.service.get_answer_counts(voter.person, voter.assignment)

        sequence.save(voter, "Vacía")

        counts = world.service.get_answer_counts(voter.person, voter.assignment)
        assert (flagged, counts) == (
            AnswerCounts(answered=0, flagged=1, blank=0),
            AnswerCounts(answered=0, flagged=0, blank=1),
        )


def test_her_newer_answer_on_the_animal_takes_the_place_of_her_blank(tmp_path: Path) -> None:
    with PartitionWorld.open(tmp_path) as world:
        sequence = AnsweredSequence(world, tmp_path)
        voter = sequence.batch.take()
        sequence.save(voter, "Vacía")
        sequence.save(voter, "Animal")

        sequence.batch.arrive_waiting()

        # Nobody else disputed her blank, and she holds it no more, so nothing waits.
        states = world.rows(
            "SELECT s.track IS NULL, a.state FROM answer a JOIN observation o ON o.id = a.id"
            " JOIN field_of_a_sequence s ON s.id = o.field_of_a_sequence"
        )
        assert set(states) == {(1, "Superseded"), (0, "Current")}
        assert world.rows(QUEUE) == []


def test_her_newer_blank_takes_the_place_of_her_answers_on_the_animals(tmp_path: Path) -> None:
    with PartitionWorld.open(tmp_path) as world:
        sequence = AnsweredSequence(world, tmp_path)
        voter = sequence.batch.take()
        sequence.save(voter, "Animal")
        sequence.save(voter, "Vacía")

        sequence.batch.arrive_waiting()

        states = world.rows(
            "SELECT s.track IS NULL, a.state FROM answer a JOIN observation o ON o.id = a.id"
            " JOIN field_of_a_sequence s ON s.id = o.field_of_a_sequence"
        )
        assert set(states) == {(0, "Superseded"), (1, "Current")}
        # Nobody else answered the animal, so it reads as if nobody had.
        animal = world.rows(
            "SELECT DISTINCT state FROM field_of_a_sequence WHERE track IS NOT NULL"
        )
        assert animal == [(FieldState.UNANNOTATED.value,)]


def test_her_blank_ends_the_animals_that_she_reported_before_it(tmp_path: Path) -> None:
    with PartitionWorld.open(tmp_path) as world:
        sequence = AnsweredSequence(world, tmp_path)
        first, second = sequence.batch.take(), sequence.batch.take()
        sequence.save(first, "Vacía")
        sequence.save(second, "Animal", also=open_track(world, sequence.batch.sequence))
        sequence.save(second, "Vacía")
        # After her blank she answers one of the two tracks, which shows a person.
        sequence.save(second, "Persona")

        sequence.batch.arrive_waiting()

        assert (ReviewReason.DISPUTED_BLANK.value, 1) not in world.rows(QUEUE)


def test_the_first_expert_who_answers_ends_the_wait_of_a_disputed_blank(tmp_path: Path) -> None:
    with PartitionWorld.open(tmp_path) as world:
        sequence = AnsweredSequence(world, tmp_path)
        first, second, expert = (
            sequence.batch.take(),
            sequence.batch.take(),
            sequence.take_as_expert(),
        )
        sequence.save(first, "Vacía")
        sequence.save(second, "Animal")
        sequence.batch.arrive_waiting()
        waited = world.rows(QUEUE)

        sequence.save(expert, "Vacía")
        sequence.batch.arrive_waiting()

        reason = ReviewReason.DISPUTED_BLANK.value
        assert ((reason, 1) in waited, (reason, 0) in world.rows(QUEUE)) == (True, True)


def test_a_newer_answer_on_one_animal_ends_the_mark_that_the_other_still_carries(
    tmp_path: Path,
) -> None:
    with PartitionWorld.open(tmp_path) as world:
        sequence = AnsweredSequence(world, tmp_path)
        voter = sequence.batch.take()
        sequence.save(voter, "Animal", setup=True, also=open_track(world, sequence.batch.sequence))
        sequence.batch.arrive_waiting()
        marked = sequence.answers.sequences_of_camera_setup()
        # Media asks about one sequence at each answer, and the mark of this one is no other's.
        asked = (sequence.batch.sequence, SequenceId(uuid.uuid4()))
        told = [sequence.answers.is_camera_setup(each) for each in asked]

        sequence.save(voter, "Animal")
        sequence.batch.arrive_waiting()

        assert marked == {sequence.batch.sequence}
        assert told == [True, False]
        assert sequence.answers.sequences_of_camera_setup() == frozenset()
        assert not sequence.answers.is_camera_setup(sequence.batch.sequence)


_NOT_IN_FORCE = {
    "superseded": "UPDATE answer SET state = 'Superseded' WHERE marked_camera_setup = ?",
    "not counted": "UPDATE answer SET counted = 0 WHERE marked_camera_setup = ?",
    "waiting": "UPDATE observation SET arrived_at = NULL"
    " WHERE id IN (SELECT id FROM answer WHERE marked_camera_setup = ?)",
}


@pytest.mark.parametrize("change", _NOT_IN_FORCE)
def test_only_an_answer_in_force_says_whether_the_sequence_is_a_camera_setup(
    tmp_path: Path, change: str
) -> None:
    with PartitionWorld.open(tmp_path) as world:
        sequence = AnsweredSequence(world, tmp_path)
        voter = sequence.batch.take()
        sequence.save(voter, "Animal", setup=True, also=open_track(world, sequence.batch.sequence))
        sequence.save(voter, "Animal")
        sequence.batch.arrive_waiting()
        read = []

        # First her newer answer without the mark loses its force, and then the marked one.
        for marked in (0, 1):
            with world.by_hand() as rows:
                rows.execute(_NOT_IN_FORCE[change], (marked,))
            read.append(sequence.answers.sequences_of_camera_setup())

        assert read == [{sequence.batch.sequence}, frozenset()]


def test_neither_her_older_answer_nor_another_person_ends_a_setup_mark(tmp_path: Path) -> None:
    with PartitionWorld.open(tmp_path) as world:
        sequence = AnsweredSequence(world, tmp_path)
        voter, other = sequence.batch.take(), sequence.batch.take()
        sequence.save(voter, "Animal", also=open_track(world, sequence.batch.sequence))
        sequence.save(voter, "Animal", setup=True)
        sequence.save(other, "Animal")

        sequence.batch.arrive_waiting()

        assert sequence.answers.sequences_of_camera_setup() == {sequence.batch.sequence}


def test_a_newer_answer_that_says_nothing_of_the_setup_leaves_her_mark(tmp_path: Path) -> None:
    with PartitionWorld.open(tmp_path) as world:
        sequence = AnsweredSequence(world, tmp_path)
        voter = sequence.batch.take()
        sequence.save(voter, "Animal", setup=True)
        # An accepted proposal is such an answer: its record carries no mark.
        ((row,),) = world.rows("SELECT id FROM answer ORDER BY id LIMIT 1")
        newest = str(row)
        with world.by_hand() as rows:
            rows.execute("UPDATE answer SET marked_camera_setup = NULL WHERE id = ?", (newest,))
            rows.execute(
                "UPDATE observation SET classification_timestamp = ? WHERE id = ?",
                ((world.clock.now() + MINUTE).isoformat(), newest),
            )

        saved = world.service.get_current_answer(voter.person, sequence.batch.sequence)

        assert saved is not None
        assert saved.marked_camera_setup


@settings(max_examples=12, deadline=None)
@given(data=st.data())
def test_every_order_of_arrival_ends_with_the_same_rows(
    tmp_path_factory: pytest.TempPathFactory, data: st.DataObject
) -> None:
    saves = data.draw(
        st.lists(
            st.tuples(
                st.integers(0, 1), st.sampled_from(["Vacía", "Animal", "Persona"]), st.booleans()
            ),
            min_size=2,
            max_size=4,
        )
    )
    read = []
    for shuffled in (False, True):
        folder = tmp_path_factory.mktemp("order")
        with PartitionWorld.open(folder) as world:
            sequence = AnsweredSequence(world, folder)
            people = [sequence.batch.take() for _ in range(2)]
            sequence.batch.arrive_waiting()
            landed = len(written(world))
            for person, kind, setup in saves:
                sequence.save(people[person], kind, setup=setup)
            records = written(world)[landed:]
            order = list(range(len(records)))
            world.receive(records, data.draw(st.permutations(order)) if shuffled else order)
            read.append(sequence.rows(people))

    assert read[0] == read[1]
