"""The answers on an individual that a coordinator counts late, while their species is Open (CE-7).

Each answer arrives before the take that it belongs to, so a decision may count it (UC-10 E23). The
species of its animal is Open then, and the answer waits (UC-48 E9). The take and the species then
arrive in either order, and both orders must end alike, since a computer may catch up with either.
"""

from collections.abc import Iterator
from dataclasses import dataclass
from pathlib import Path

import pytest

from pacha.annotation.late_answers import with_left_out_answers
from pacha.shared_kernel.enumerations import Role
from pacha.shared_kernel.errors import InvalidInputError
from pacha.shared_kernel.identifiers import PersonId
from pacha.shared_kernel.records import Record, Verdict, new_record_id
from pacha.shared_kernel.values import ArrivalKey
from tests.support.annotation import PartitionWorld
from tests.support.bus import stamp_at
from tests.support.species_votes import SpeciesVotes
from tests.support.take import Scene


@dataclass
class _LateName:
    """A person whose role ended before her take and her answer on an individual arrived.

    Attributes:
        votes: The animal, whose species field is Open.
    """

    votes: SpeciesVotes

    def give(self, former: Role) -> tuple[Record, Record]:
        """Make the take of a person who held a role, and her answer that names a bear."""
        world, offer = self.votes.scene.world, self.votes.scene.review.offer
        person = self.votes.scene.review.another_expert(former)
        take = Scene(world).foreign_take(person, offer)
        given = self.votes.individual_answer(
            self.votes.expert(), self.votes.scene.individual("Bear 1")
        )
        body = {**given.body, "classified_by": str(person), "assignment": str(take.identifier)}
        self._end_role(person, former)
        return take, given.model_copy(update={"author": person, "body": body})

    def _end_role(self, person: PersonId, role: Role) -> None:
        world = self.votes.scene.world
        world.minutes += 1
        stamp = stamp_at(world.minutes)
        world.people.removals[person, role] = ArrivalKey(stamp, new_record_id(stamp))

    def count(self, answer: Record) -> None:
        """Land her late answer as the history hands it once a decision counts it (CE-7)."""
        self.votes.land(answer.model_copy(update={"counted_by_decision": True}))

    def finish(self, take: Record, *, species_first: bool) -> None:
        """Land her take, and the vote that makes the species Final on the bear, in one order."""
        bear, world = self.votes.scene.catalogue.species, self.votes.scene.world
        agreeing = self.votes.species_answer(self.votes.expert(), bear)
        if species_first:
            self.votes.land(agreeing)
        world.arrive(take, verdict=Verdict.NOT_COUNTED)
        if not species_first:
            self.votes.land(agreeing)

    def read(self, answer: Record) -> tuple[object, ...]:
        """Read whether the answer counts, the species' mark, its role and its field's lead."""
        (found,) = self.votes.scene.world.rows(
            "SELECT a.counted, a.stopped_by_species, a.author_role, round(f.lead, 2) FROM answer a"
            " JOIN observation o ON o.id = a.id"
            " JOIN field_of_a_sequence f ON f.id = o.field_of_a_sequence WHERE a.id = ?",
            str(answer.identifier),
        )
        return found


@pytest.fixture(name="late")
def _late(tmp_path: Path) -> Iterator[_LateName]:
    with PartitionWorld.open(tmp_path / "world") as world:
        votes = SpeciesVotes.take(world)
        # One expert is too few for the species, so an answer on the individual waits.
        votes.land(votes.species_answer(votes.expert(), votes.scene.catalogue.species))
        yield _LateName(votes)


@pytest.mark.parametrize("species_first", [True, False])
def test_the_answer_of_a_former_annotator_never_counts_once_her_review_take_arrives(
    late: _LateName, *, species_first: bool
) -> None:
    take, answer = late.give(Role.ANNOTATOR)
    late.count(answer)
    waiting = late.read(answer)

    late.finish(take, species_first=species_first)

    # Her take shows that she had held no role for the work (UC-10 E23).
    assert waiting == (0, 1, None, 0.0)
    assert late.read(answer) == (0, None, None, 0.0)


@pytest.mark.parametrize("species_first", [True, False])
def test_the_answer_of_a_former_expert_votes_in_the_role_of_her_take(
    late: _LateName, *, species_first: bool
) -> None:
    take, answer = late.give(Role.EXPERT)
    late.count(answer)

    late.finish(take, species_first=species_first)

    # A late act that a coordinator counts votes as one in time (CE-7).
    assert late.read(answer) == (1, 0, "expert", 3.48)


def test_a_late_answer_that_waits_for_its_species_is_no_act_left_to_decide(
    late: _LateName,
) -> None:
    coordinator = late.votes.scene.review.another_expert(Role.COORDINATOR)
    _, answer = late.give(Role.EXPERT)
    late.count(answer)

    # Another coordinator counted it meanwhile, and the species alone keeps it from counting.
    with pytest.raises(InvalidInputError, match="list of late acts"):
        late.votes.scene.world.service.get_late_acts_effect(coordinator, {answer.identifier})


def test_a_late_take_left_out_no_answer_that_waits_for_its_species(late: _LateName) -> None:
    world = late.votes.scene.world
    take, answer = late.give(Role.EXPERT)
    late.count(answer)
    with world.by_hand() as rows:
        rows.execute(
            "INSERT INTO late_answer_decision (record, answer) VALUES (?, ?)",
            (str(new_record_id(stamp_at(world.minutes))), str(answer.identifier)),
        )

    acts = with_left_out_answers(world.own.connection, {take.identifier})

    # The species alone keeps her answer from counting, so the take brings nothing back.
    assert acts == {take.identifier}
