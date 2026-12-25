"""The preview of a decision on late answers gives what the decision then changes (CE-7).

Annotators answered the list field and the count of one sequence. One of them handed her batch
back before her answers arrived, so they wait for a coordinator. Each test compares the preview
with the rows that the decision leaves, or with the figures of the default rule.
"""

import dataclasses
import datetime as dt
import json
import uuid
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path
from typing import Final

import pytest

from pacha.annotation.defaults import DEFAULT_RULE
from pacha.annotation.late_answers import LATE_ACTS_DECISION
from pacha.annotation.rule_effect import NO_EFFECT
from pacha.shared_kernel.dtos import RuleEffect, StationPositionChange
from pacha.shared_kernel.enumerations import FieldState, HandBackReason, NotCountedReason, Role
from pacha.shared_kernel.identifiers import ObservationFieldId, PersonId, RecordId, SpeciesId
from pacha.shared_kernel.values import ArrivalKey
from tests.support.annotation import PartitionWorld
from tests.support.answers import START
from tests.support.bus import stamp_at
from tests.support.consensus import FakeExperts, VoteScene
from tests.support.records import sample_record
from tests.support.stations import FakeStations

_MESSAGE: Final = RecordId(uuid.UUID(int=7))


@dataclass
class _Late:
    """A sequence with the answers of some annotators, and one annotator's late answers.

    Attributes:
        votes: The sequence, its batch and the annotators.
        coordinator: The coordinator who asks for the preview.
        answers: The late answers, to the list field and to the count.
    """

    votes: VoteScene
    coordinator: PersonId
    answers: frozenset[RecordId]

    def preview(self) -> RuleEffect:
        return self.votes.world.service.get_late_acts_effect(self.coordinator, set(self.answers))

    def count(self) -> None:
        """Land the coordinator's decision that counts the late answers."""
        named = [str(answer) for answer in sorted(self.answers)]
        body = {"records": named, "choice": "Count", "folder": "SharedFolder"}
        record = sample_record(record_type=LATE_ACTS_DECISION).model_copy(update={"body": body})
        self.votes.arrive([record])

    def discard(self) -> None:
        """Discard the late answers, as a coordinator does with a person's answers (D-900)."""
        with self.votes.world.own.transaction() as connection:
            for answer in map(str, self.answers):
                connection.execute(
                    "INSERT INTO discard_discarded_answers VALUES (?, ?)",
                    (str(uuid.uuid4()), answer),
                )
                connection.execute(
                    "UPDATE answer SET not_counted_reason = ? WHERE id = ?",
                    (NotCountedReason.DISCARDED_BY_A_COORDINATOR.value, answer),
                )

    def finish_count(self) -> None:
        """Make the count Final by hand, which leaves the list as the one field to finish."""
        with self.votes.world.by_hand() as rows:
            rows.execute(
                "UPDATE field_of_a_sequence SET state = 'Final' WHERE field = ?",
                (str(self.votes.answers.number),),
            )

    def author(self) -> PersonId:
        """Read who gave the late answers."""
        ((author,),) = self.votes.world.rows(
            "SELECT DISTINCT classified_by FROM answer"
            " WHERE id IN (SELECT value FROM json_each(?))",
            json.dumps([str(answer) for answer in self.answers]),
        )
        return PersonId(uuid.UUID(str(author)))

    def code(self) -> str:
        """Read the code of the batch."""
        batch = str(self.votes.answers.offer.batch)
        ((code,),) = self.votes.world.rows("SELECT code FROM batch WHERE id = ?", batch)
        return str(code)

    def states(self) -> dict[str, str]:
        """Read the state of each field of the sequence."""
        rows = self.votes.world.rows("SELECT field, state FROM field_of_a_sequence")
        return {str(field): str(state) for field, state in rows}


@contextmanager
def _late(
    folder: Path,
    *,
    agreeing: int,
    says: tuple[int, str] = (0, "2"),
    sensitive: bool = False,
    experts: FakeExperts | None = None,
) -> Iterator[_Late]:
    """Let some annotators agree on both fields, and land one more person's answers too late.

    Args:
        folder: A folder of the test's own.
        agreeing: How many annotators chose the first value and counted two animals.
        says: The place of the value that the late annotator chose, and her count.
        sensitive: Whether the list field is the species field, whose first value is sensitive.
        experts: The experts on hand; none by default.
    """
    with PartitionWorld.open(folder, experts=experts) as world:
        votes = VoteScene.found(world)
        if experts is not None:
            experts.organisation = world.people.organisation
        if sensitive:
            votes.make_species(sensitive=True)
        late = votes.annotator()
        with world.outbox.held() as held:
            votes.answer(late, votes.answers.values[says[0]], count=says[1])
        world.service.hand_back_assignment(
            late.person, late.assignment, HandBackReason.NO_TIME, None
        )
        votes.arrive_written()
        for place in range(agreeing):
            votes.answer(votes.first if place == 0 else votes.annotator())
            votes.arrive_written()
        votes.arrive(list(held))
        coordinator = PersonId(uuid.uuid4())
        world.people.give(coordinator, Role.COORDINATOR)
        # The coordinator asks once every answer arrived, so the preview's instant follows them.
        world.clock.advance(stamp_at(world.minutes + 1) - world.clock.now())
        answers = frozenset(each.identifier for each in list(held) if each.type == "Answer")
        yield _Late(votes, coordinator, answers)


def test_a_late_answer_that_contradicts_final_fields_shows_what_it_reopens(tmp_path: Path) -> None:
    with _late(tmp_path, agreeing=3, says=(1, "9")) as late:
        before = late.states()

        effect = late.preview()
        late.count()

        after = late.states()
        code = late.code()
    fields = {str(each.field) for each in effect.leaving_final}
    assert set(before.values()) == {FieldState.FINAL.value}
    assert fields == {name for name, state in after.items() if state != before[name]} != set()
    assert effect.becoming_final == ()
    assert {each.asked for each in effect.leaving_final} == {DEFAULT_RULE.ordinary_target}
    assert all(each.sureness < each.asked for each in effect.leaving_final)
    assert [(each.batch, each.people_difference) for each in effect.batches_needing_more] == [
        (code, 1)
    ]
    assert effect.batches_holding_more == ()
    assert [(each.becomes_done, each.batch) for each in effect.sequences_done_changing] == [
        (False, code)
    ]


@pytest.mark.parametrize("species", [False, True], ids=["both fields", "the species alone"])
def test_late_answers_that_finish_a_sequence_leave_nothing_to_whoever_still_holds_it(
    tmp_path: Path, *, species: bool
) -> None:
    # Two more annotators hold the batch and answered nothing. The two who agree and the late one
    # finish the sequence, so nobody needs an answer of either holder.
    with _late(tmp_path, agreeing=2) as late:
        if species:
            late.votes.make_species(sensitive=False)
            late.finish_count()
        waiting = [late.votes.annotator() for _ in range(2)]

        effect = late.preview()

        code = late.code()
        name_of = late.votes.world.people.display_name_of
        named = {(voter.assignment, name_of(voter.person)) for voter in waiting}
    assert len(effect.becoming_final) == (1 if species else 2)
    completing = effect.assignments_becoming_complete
    assert {(each.assignment, each.person) for each in completing} == named
    assert [(each.batch, each.people_difference) for each in effect.batches_holding_more] == [
        (code, -2)
    ]
    assert effect.batches_needing_more == ()
    assert [each.becomes_done for each in effect.sequences_done_changing] == [True]


@pytest.mark.parametrize("discarded", [False, True])
def test_a_batch_that_nobody_has_to_answer_any_more_needs_no_person(
    tmp_path: Path, *, discarded: bool
) -> None:
    # The late annotator handed her batch back, so two people hold a batch that three answered.
    with _late(tmp_path, agreeing=2) as late:
        if discarded:
            late.discard()

        effect = late.preview()

    assert len(effect.becoming_final) == 2
    assert effect.batches_needing_more == ()


def test_counting_discarded_answers_leaves_nothing_to_an_author_who_took_the_batch_again(
    tmp_path: Path,
) -> None:
    # Only she and one more annotator answered, so the fields stay Open and she is asked again.
    with _late(tmp_path, agreeing=1) as late:
        late.discard()
        author = late.author()
        late.votes.world.service.take_batch(author, late.votes.answers.offer.batch)
        late.votes.arrive_written()

        effect = late.preview()

        name = late.votes.world.people.display_name_of(author)
    assert effect.becoming_final == ()
    assert [each.person for each in effect.assignments_becoming_complete] == [name]


def test_a_discarded_answer_fills_its_place_in_the_batch_once_more(tmp_path: Path) -> None:
    with _late(tmp_path, agreeing=3, says=(1, "9")) as late:
        late.discard()

        effect = late.preview()

    assert [each.people_difference for each in effect.batches_needing_more] == [1]


def test_a_sensitive_species_shows_its_target_and_the_experts_of_the_decisions_instant(
    tmp_path: Path,
) -> None:
    # An expert was active when the answers arrived, so the species needed one. She left since,
    # and the waiver then lets enough annotators make the field Final (D-273, D-947).
    landed = ArrivalKey(START - dt.timedelta(days=1), RecordId(uuid.UUID(int=0)))
    expert = PersonId(uuid.uuid4())
    experts = FakeExperts(grants=[(expert, Role.EXPERT, landed.stamp, landed)])
    with _late(tmp_path, agreeing=3, sensitive=True, experts=experts) as late:
        needed = late.preview()
        now = late.votes.world.clock.now()
        experts.remove(expert, ArrivalKey(now, RecordId(uuid.UUID(int=0))))

        alone = late.preview()

        species = late.votes.answers.listed
    assert needed.becoming_final == ()
    assert [(each.field, each.asked) for each in alone.becoming_final] == [
        (species, DEFAULT_RULE.sensitive_target)
    ]


@pytest.mark.parametrize("says", [(0, "2"), (1, "2")], ids=["agrees", "contradicts"])
def test_a_late_species_shows_what_happens_to_the_individual_that_nobody_answered_late(
    tmp_path: Path, says: tuple[int, str]
) -> None:
    # An individual belongs to a species, so its answer votes only while the species is Final
    # (UC-48 E9). The seeded individual lacks answers to stay Final, so it leaves Final in both
    # cases. Its sureness falls to one half once its answer no longer votes.
    with _late(tmp_path, agreeing=3, says=says) as late:
        late.votes.make_species(sensitive=False)
        individual = _named_by_an_expert(late)

        effect = late.preview()

    (sureness,) = [each.sureness for each in effect.leaving_final if each.field == individual]
    assert (sureness == 0.5) is (says[0] == 1)


@pytest.mark.parametrize(("names_species", "protected"), [(True, ("ST22", "ST23")), (False, ())])
def test_a_late_answer_shows_the_stations_that_its_species_would_protect(
    tmp_path: Path, *, names_species: bool, protected: tuple[str, ...]
) -> None:
    with _late(tmp_path, agreeing=2, sensitive=names_species) as late:
        answers = late.votes.answers
        species = SpeciesId(answers.values[0])
        stations = late.votes.world.stations
        assert isinstance(stations, FakeStations)
        stations.late[answers.sequence, species] = ["ST23", "ST22"]

        effect = late.preview()

    assert effect.stations_changing == tuple(
        StationPositionChange(station=code, from_km=1, to_km=11) for code in protected
    )


def test_a_group_of_acts_without_an_answer_moves_nothing(tmp_path: Path) -> None:
    # Annotation holds no answer of this identifier, as of a late message (UC-45 E2).
    with _late(tmp_path, agreeing=2) as late:
        effect = dataclasses.replace(late, answers=frozenset({_MESSAGE})).preview()

    assert effect == NO_EFFECT


def _named_by_an_expert(late: _Late) -> ObservationFieldId:
    """Seed the individual of the animal, Final with an expert's answer, and give its field."""
    votes = late.votes
    field, row, answer = (str(uuid.uuid4()) for _ in range(3))
    with votes.world.by_hand() as rows:
        # The field copies the list field of the same organisation, except for its kind.
        rows.execute(
            "CREATE TEMP TABLE made AS SELECT * FROM observation_field WHERE id = ?",
            (str(votes.answers.listed),),
        )
        rows.execute("UPDATE made SET id = ?, kind = 'individual'", (field,))
        rows.execute("INSERT INTO observation_field SELECT * FROM made")
        rows.execute("DROP TABLE made")
        rows.execute(
            "INSERT INTO field_of_a_sequence (id, state, lead, answers_still_needed,"
            " needs_another_expert, final_under_waiver, names_sensitive_species, disputed_blank,"
            " refused, arrived_at, sequence, shown_by, field, track)"
            " SELECT ?, 'Final', 0.0, 0, 0, 0, 0, 0, 0, arrived_at, sequence, '[]', ?, track"
            " FROM field_of_a_sequence WHERE field = ?",
            (row, field, str(votes.answers.listed)),
        )
        rows.execute(
            "INSERT INTO observation (id, classification_method, classification_timestamp,"
            " arrived_at, sequence, field_of_a_sequence, named_individual)"
            " SELECT ?, 'human', arrived_at, arrived_at, sequence, id, ?"
            " FROM field_of_a_sequence WHERE id = ?",
            (answer, str(uuid.uuid4()), row),
        )
        rows.execute(
            "INSERT INTO answer (id, answer_kind, flagged, time_estimated, counted,"
            " accepted_proposal, locked, not_blind, blanked, state, classified_by, author_role,"
            " picked_views, accepted_from)"
            " VALUES (?, 'value', 0, 0, 1, 0, 0, 0, 0, 'Current', ?, 'expert', '[]', '[]')",
            (answer, str(uuid.uuid4())),
        )
    return ObservationFieldId(uuid.UUID(field))
