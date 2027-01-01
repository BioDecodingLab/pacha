"""Answers on the species and the individual of one animal, landed as the records they are.

The steps of UC-48 E2 and E9 and the tests of the judge need a species field that answers make
Final, reopen and make Final again. The scene's own ``settle_species`` writes the state of that
field, so the answers here arrive as records and the consensus rule derives it.
"""

import json
import uuid
from collections.abc import Sequence
from dataclasses import dataclass
from typing import Self

from pacha.annotation.consensus.rule import arrival_order
from pacha.annotation.domain import Individual
from pacha.shared_kernel.identifiers import (
    AssignmentId,
    IndividualId,
    MediaId,
    PersonId,
    SpeciesId,
)
from pacha.shared_kernel.records import Record, new_record_id
from tests.support.annotation import SEEDED_ARRIVAL, PartitionWorld
from tests.support.annotation_founding import founding_record
from tests.support.identification import IdentificationScene
from tests.support.records import sample_record


@dataclass
class SpeciesVotes:
    """Experts who answer the species and the individual of the scene's first animal.

    Attributes:
        scene: The animal, its review batch and its catalogue.
    """

    scene: IdentificationScene

    @property
    def landed(self) -> list[Record]:
        """Every record that arrived in the world, in arrival order, as a replay takes them."""
        arrivals = self.scene.world.history.arrivals
        return [arrivals[key].record for key in sorted(arrivals, key=arrival_order)]

    @classmethod
    def take(cls, world: PartitionWorld) -> Self:
        """Found the organisation, whose rule judges the answers, and take the review batch.

        Args:
            world: A fresh world.

        Returns:
            The votes, whose animal has its species field Final with no answer yet.
        """
        made = cls(IdentificationScene.take(world))
        made.land(founding_record(world.clock), *made.scene.review.scene.written())
        made.scene.settle_species(made.scene.track)
        made.list_species(made.scene.catalogue.species, "Oso andino")
        return made

    def list_species(self, species: SpeciesId, name: str) -> SpeciesId:
        """Put a species on the list of the species field, so that the field can be Final on it.

        Args:
            species: The species.
            name: Its name on the screen.

        Returns:
            The same species.
        """
        with self.scene.world.own.transaction() as connection:
            connection.execute(
                "INSERT OR REPLACE INTO field_value (id, name, definition, shown_first,"
                " camtrap_term, added_at, retired, field, position)"
                " VALUES (?, ?, NULL, 0, NULL, ?, 0, ?, 0)",
                (
                    str(species),
                    json.dumps({"es": name}),
                    SEEDED_ARRIVAL,
                    str(self.scene.species_field),
                ),
            )
        return species

    def another_species(self) -> SpeciesId:
        """Add a second species identified individually, on the list of the species field."""
        return self.list_species(self.scene.another_species(), "Puma")

    def expert(self, name: str | None = None) -> PersonId:
        """Let one more expert take the review batch, so that her answers count.

        Args:
            name: Her name, when a step gives one.

        Returns:
            Her identifier.
        """
        world, expert = self.scene.world, self.scene.review.another_expert()
        if name is not None:
            world.people.names[expert] = name
        acts = len(world.outbox.appended)
        world.service.take_batch(expert, self.scene.review.offer.batch)
        self.land(*(record for act in world.outbox.appended[acts:] for record in act))
        return expert

    def land(self, *records: Record) -> None:
        """Land records in the order given.

        Args:
            *records: The records.
        """
        self.scene.world.arrive(*records)

    def species_answer(self, author: PersonId, species: SpeciesId) -> Record:
        """Make her answer on the animal's species, which has not arrived.

        Args:
            author: An expert of the batch.
            species: The species that she names.

        Returns:
            The answer's record.
        """
        ((row,),) = self.scene.world.rows(
            "SELECT id FROM field_of_a_sequence WHERE field = ? AND track = ?",
            str(self.scene.species_field),
            str(self.scene.track),
        )
        return self._answer(author, str(row), values=[str(species)])

    def individual_answer(
        self, author: PersonId, individual: IndividualId | None, views: Sequence[MediaId] = ()
    ) -> Record:
        """Make her answer on the animal's individual, which has not arrived.

        Args:
            author: An expert of the batch.
            individual: The individual that she names, or None for «not identifiable».
            views: The views that she picks, each showing the left flank.

        Returns:
            The answer's record.
        """
        named = None if individual is None else str(individual)
        return self._answer(
            author,
            str(self.scene.review.field),
            answer_kind="unknown" if individual is None else "value",
            named_individual=named,
            picked_views=[str(view) for view in views],
            view_flanks=[{"medium": str(view), "flank": "left"} for view in views],
        )

    def proposal(
        self, author: PersonId, species: SpeciesId | None = None
    ) -> tuple[IndividualId, Record]:
        """Make the record of a new individual with no code, as her proposal writes it.

        Args:
            author: Who proposes it.
            species: Its species; None gives the species of the scene's catalogue.

        Returns:
            The individual and its record, which has not arrived.
        """
        made = sample_record()
        proposed = Individual.create(
            species or self.scene.catalogue.species, None, None, set(), made_at=made.time
        )
        parts = {
            "identifier": proposed.record,
            "type": proposed.record_type,
            "author": author,
            "body": proposed.body(),
        }
        return proposed.id, made.model_copy(update=parts)

    def _answer(self, author: PersonId, row: str, **parts: object) -> Record:
        made = sample_record()
        body = {
            "sequence": str(self.scene.sequence),
            "field_of_a_sequence": row,
            "assignment": str(self._assignment_of(author)),
            "classified_by": str(author),
            "classification_timestamp": made.time.isoformat(),
            "answer_kind": "value",
            "values": [],
            "accepted_from": [],
            **parts,
        }
        return made.model_copy(
            update={"identifier": new_record_id(made.time), "author": author, "body": body}
        )

    def _assignment_of(self, author: PersonId) -> AssignmentId:
        ((assignment,),) = self.scene.world.rows(
            "SELECT id FROM assignment WHERE holder = ?", str(author)
        )
        return AssignmentId(uuid.UUID(str(assignment)))
