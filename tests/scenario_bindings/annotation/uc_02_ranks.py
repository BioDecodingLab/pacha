"""The steps of UC-02 V3: Nora can name only the genus, and an expert after her can do no more.

The list field of Nora's batch plays the species field, so the binding gives it a species list
with the genus Leopardus and two species of it, all of one family. The world has an expert on hand
besides Selma until the scenario makes Selma the only one.

Two steps say what later answers would do: whether an answer counts at the genus and above, and how
long a species stays on the coordinators' list. A Then step leaves the state as it found it, so
those answers arrive in a copy of the world's file.
"""

import uuid
from typing import TYPE_CHECKING, Final

from pacha.annotation.consensus.field_states import FieldStates
from pacha.annotation.domain import READY_DOUBT
from pacha.shared_kernel.dtos import AnswerView, DoubtfulFieldLine
from pacha.shared_kernel.enumerations import (
    FieldKind,
    FieldState,
    ReviewHolding,
    ReviewReason,
    Role,
    TaxonRank,
)
from pacha.shared_kernel.identifiers import (
    FieldOfASequenceId,
    FieldValueId,
    PersonId,
    TrackId,
)
from tests.acceptance.steps.scenario import Step
from tests.support.annotation import PartitionWorld
from tests.support.answers import START, AnswerScene, give_facts, given_value
from tests.support.consensus import (
    FakeExperts,
    Voter,
    land_waiting,
    open_track,
    record_track,
    take_batch,
)
from tests.support.consult_scene import STATION, consult_scope
from tests.support.copied_world import copied_world, final_ranks_of
from tests.support.review_votes import seed_vote
from tests.support.take import Offer, Scene

if TYPE_CHECKING:
    from collections.abc import Callable

    from tests.scenario_bindings.annotation.uc_02 import AnswerWorld

_GENUS: Final = "Leopardus"
_SPECIES: Final = ("Leopardus tigrinus", "Leopardus wiedii")
_RANKS_ABOVE_THE_GENUS: Final = (TaxonRank.FAMILY, TaxonRank.ORDER, TaxonRank.CLASS)
_SCOPE: Final = consult_scope(STATION)


class RankSteps:
    """Performs the steps of V3 over the world of one scenario."""

    def __init__(self, world: "AnswerWorld", experts: FakeExperts) -> None:
        """Keep the world whose batch the steps work on, and the experts that its rule reads.

        Args:
            world: The world of the scenario.
            experts: The experts on hand, which the step on Selma changes.
        """
        self._world = world
        self._experts = experts
        self._selma: Voter | None = None
        self._offer: Offer | None = None

    @property
    def _scene(self) -> AnswerScene:
        return self._world.scene_now

    # --- Given and When

    def given(self, step: Step) -> bool:
        """Arrange a Given step of V3.

        Args:
            step: The step.

        Returns:
            True when this module arranged it; False leaves it to the world.
        """
        arrange: dict[str, Callable[[], None]] = {
            "the batch asks the species for small cats": self._list_small_cats,
            "a sequence shows a small spotted cat that is a tigrillo or a margay": (
                self._world.one_animal_track
            ),
            '"Selma", an expert who also holds the annotator role, is the only active expert of'
            " the organisation": self._only_selma,
        }
        arranged = arrange.get(step.text) if step.flow == "V3" else None
        if arranged is None:
            return False
        arranged()
        return True

    def when(self, step: Step) -> bool:
        """Carry out a When step of V3.

        Args:
            step: The step.

        Returns:
            True when this module performed it; False leaves it to the world.
        """
        perform: dict[str, Callable[[], None]] = {
            'Nora answers the genus "Leopardus"': self._nora_answers,
            'Selma answers the genus "Leopardus" on another sequence': self._selma_answers,
        }
        performed = perform.get(step.text) if step.flow == "V3" else None
        if performed is None:
            return False
        performed()
        return True

    def _list_small_cats(self) -> None:
        world = self._world
        with world.world.own.transaction() as connection:
            connection.execute(
                "UPDATE observation_field SET kind = ? WHERE id = ?",
                (FieldKind.SPECIES.value, str(self._scene.listed)),
            )
        groups = {rank: str(uuid.uuid4()) for rank in _RANKS_ABOVE_THE_GENUS}
        for name in (_GENUS, *_SPECIES):
            world.add_value(name)
            value = str(world.values[name])
            rank = TaxonRank.GENUS if name == _GENUS else TaxonRank.SPECIES
            with world.world.own.transaction() as connection:
                connection.execute(
                    "INSERT INTO species (id, scientific_name, rank, sensitive,"
                    " identified_individually) VALUES (?, ?, ?, 0, 0)",
                    (value, name, rank.value),
                )
                connection.executemany(
                    "INSERT INTO species_taxonomic_group (species, rank, taxonomic_group)"
                    " VALUES (?, ?, ?)",
                    [(value, each.value, group) for each, group in groups.items()],
                )

    def _nora_answers(self) -> None:
        self._world.record_now(self._scene.chose(self._world.values[_GENUS]))

    def _only_selma(self) -> None:
        self._experts.grants.clear()
        selma = self._experts.grant(Role.EXPERT, START)
        self._world.world.people.give(selma, Role.EXPERT, Role.ANNOTATOR)
        self._offer = Scene(self._world.world).annotation_batch(
            sequences=1, founded=(self._scene.listed,)
        )
        self._world.world.media.sizes[self._offer.batch] = 1_000
        give_facts(self._world.world, self._offer.sequences)
        self._selma = take_batch(self._world.world, self._offer, selma)

    def _selma_answers(self) -> None:
        sequence = self._hers.sequences[0]
        track = open_track(self._world.world, sequence, (self._scene.listed,))
        self._answer(self._world.world, self._voter, self._hers, track, _GENUS)

    @property
    def _voter(self) -> Voter:
        assert self._selma is not None, "the Given step on Selma comes first"
        return self._selma

    @property
    def _hers(self) -> Offer:
        assert self._offer is not None, "the Given step on Selma comes first"
        return self._offer

    def _answer(
        self, world: PartitionWorld, voter: Voter, offer: Offer, track: TrackId, name: str
    ) -> None:
        # Nora's batch asks the count beside the species, and Selma's asks the species alone.
        given = {self._scene.listed: str(self._world.values[name]), self._scene.number: "1"}
        answers = [given_value(asked, given[asked]) for asked in offer.fields]
        record_track(world, voter, offer.sequences[0], track, *answers)
        land_waiting(world)

    # --- Then

    def then(self, step: Step) -> bool | None:
        """Tell whether what a Then step of V3 states holds.

        Args:
            step: The step to read.

        Returns:
            Whether it holds, or None for a step that this module does not read.
        """
        holds: dict[str, Callable[[], bool]] = {
            'PACHA keeps "Leopardus" as the answer of Nora, which counts at the genus and at'
            " every rank above it": self._counts_at_the_genus,
            'PACHA sends the species to the experts with the doubt "I don\'t know"': (
                self._waits_with_the_ready_doubt
            ),
            "Nora does not flag the species": self._no_flag_of_hers,
            "PACHA does not offer Selma the species of that sequence again": self._not_offered,
            "PACHA lists that species on the coordinators' first screen under"
            ' "necesita otro experto o un especialista"': self._on_the_coordinators_list,
            "the species stays on that list until a second expert or a specialist answers it": (
                self._stays_until_answered
            ),
        }
        check = holds.get(step.text) if step.flow == "V3" else None
        return None if check is None else check()

    def _counts_at_the_genus(self) -> bool:
        # Two more annotators name two species of the genus. The three then agree on the genus
        # and on every rank above it, and the two alone would not (D-691, D-293).
        named = self._world.world.rows(
            "SELECT v.field_value FROM observation_values v JOIN answer a ON a.id = v.observation"
            " WHERE a.classified_by = ? AND a.counted = 1",
            str(self._scene.holder),
        )
        scene = self._scene
        reached: list[set[str]] = []
        with copied_world(self._world.world) as later:
            for name in _SPECIES:
                self._answer(later, take_batch(later, scene.offer), scene.offer, scene.track, name)
                reached.append(final_ranks_of(later, self._row(scene.offer)))
        return named == [(str(self._world.values[_GENUS]),)] and reached == [
            set(),
            {rank.value for rank in (TaxonRank.GENUS, *_RANKS_ABOVE_THE_GENUS)},
        ]

    def _waits_with_the_ready_doubt(self) -> bool:
        line = self._line(self._scene.offer)
        return (
            (line.reason, line.holding) == (ReviewReason.FLAG, ReviewHolding.WAITING_OUTSIDE_BATCH)
            and (doubt := self._answer_of_nora().doubt) is not None
            and (doubt.reason, doubt.text) == (ReviewReason.FLAG, READY_DOUBT)
        )

    def _no_flag_of_hers(self) -> bool:
        kept = self._world.world.rows(
            "SELECT flagged FROM answer WHERE classified_by = ?", str(self._scene.holder)
        )
        # Her two answers are the species and the count.
        return kept == [(0,), (0,)] and not self._answer_of_nora().flagged

    def _answer_of_nora(self) -> AnswerView:
        (answer,) = self._world.world.service.list_answers_on_field(
            self._someone(Role.EXPERT), self._row(self._scene.offer)
        )
        return answer

    def _not_offered(self) -> bool:
        # Neither her annotation batch nor her review work brings the species back to her.
        service = self._world.world.service
        selma = self._voter
        return (
            service.get_next_sequence(selma.person, selma.assignment) is None
            and service.get_next_doubtful_field(selma.person, None, local_media_only=False) is None
        )

    def _on_the_coordinators_list(self) -> bool:
        return self._line(self._hers).holding is ReviewHolding.NEEDS_ANOTHER_EXPERT

    def _stays_until_answered(self) -> bool:
        # An annotator's answer leaves the species on the list. The species of a second expert, or
        # of a specialist, takes it off.
        species = _SPECIES[0]
        row = self._row(self._hers)
        with copied_world(self._world.world) as later:
            (track,) = later.rows("SELECT track FROM field_of_a_sequence WHERE id = ?", str(row))
            voter = take_batch(later, self._hers)
            self._answer(later, voter, self._hers, TrackId(uuid.UUID(str(track[0]))), species)
            still_there = self._listed(later, row)
        return still_there and not any(
            self._listed_after(role, row, self._world.values[species])
            for role in (Role.EXPERT, Role.SPECIALIST)
        )

    def _listed_after(self, role: Role, row: FieldOfASequenceId, species: FieldValueId) -> bool:
        # The answer is seeded with its role, since no task records yet the role in which a
        # specialist answers an escalation.
        second = self._experts.grant(role, START)
        with copied_world(self._world.world) as later:
            seed_vote(later, second, species, role=role, row=row)
            with later.own.transaction() as connection:
                FieldStates(connection, self._experts).derive(row)
            listed = self._listed(later, row)
        self._experts.grants.pop()
        return listed

    @staticmethod
    def _listed(world: PartitionWorld, row: FieldOfASequenceId) -> bool:
        ((state, needs_another),) = world.rows(
            "SELECT state, needs_another_expert FROM field_of_a_sequence WHERE id = ?", str(row)
        )
        return (state, needs_another) == (FieldState.OPEN.value, 1)

    def _line(self, offer: Offer) -> DoubtfulFieldLine:
        # The coordinator's queue shows one line for the species of the sequence.
        world = self._world.world
        world.consult.covered[_SCOPE] = frozenset(offer.sequences)
        queue = world.service.get_review_queue(
            self._someone(Role.COORDINATOR), _SCOPE, None, self._scene.listed
        )
        (line,) = queue.lines
        assert line.sequence_field == self._row(offer)
        return line

    def _row(self, offer: Offer) -> FieldOfASequenceId:
        ((row,),) = self._world.world.rows(
            "SELECT id FROM field_of_a_sequence WHERE sequence = ? AND field = ?",
            str(offer.sequences[0]),
            str(self._scene.listed),
        )
        return FieldOfASequenceId(uuid.UUID(str(row)))

    def _someone(self, role: Role) -> PersonId:
        return self._world.world.people.give(PersonId(uuid.uuid4()), role)
