"""The contract bindings of the eleven queries of the catalogue of individuals (UC-49).

A binding arranges each clause in a fresh world, with one individual made through the service
and the rows that the catalogue's scene adds, then reads the result clause back from those rows
(tests/contracts/operations/contract.py). The expert, the species and the codes are invented.
"""

import uuid
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Self

from pacha.shared_kernel.dtos import IndividualMerge
from pacha.shared_kernel.enumerations import (
    IndividualState,
    MergeRefusalReason,
    Role,
    TaxonRank,
)
from pacha.shared_kernel.identifiers import IndividualId, MergeId, SequenceId
from tests.contracts.operations.contract import Call, Clause
from tests.support.annotation import PartitionWorld
from tests.support.catalogue import EXPERT, Catalogue, both_flanks
from tests.support.catalogue_contract import CatalogueBinding
from tests.support.catalogue_scene import answered, final_species, sighting

CODE = "Bear 1"
WORDING = "spectacle marks"


@dataclass
class CatalogueQueryBinding(CatalogueBinding):
    """What the eleven bindings share: one individual with a characteristic and two photos.

    Attributes:
        sequence: The sequence that two individuals appear together in.
    """

    sequence: SequenceId | None = None

    @classmethod
    @contextmanager
    def open(cls, folder: Path) -> Iterator[Self]:
        """Open a world whose expert holds the role, with its individual."""
        with PartitionWorld.open(folder) as world:
            world.people.give(EXPERT, Role.EXPERT)
            binding = cls(Catalogue(world))
            binding.characteristics = [binding.catalogue.characteristic(WORDING)]
            binding.individual = binding.catalogue.individual(
                binding.catalogue.draft(
                    CODE,
                    characteristics=frozenset(binding.characteristics),
                    photos=both_flanks(),
                )
            )
            yield binding

    @property
    def named(self) -> IndividualId:
        """The individual that the scene made."""
        assert self.individual is not None
        return self.individual

    def call(self, **arguments: object) -> Call:
        """Give the call of the service with the expert's arguments."""
        return Call(self.world.service, {"expert": EXPERT, **arguments})

    def row(self, statement: str, *parameters: object) -> tuple[object, ...]:
        """Read the first row of a statement over the module's file."""
        return self.world.rows(statement, *(str(p) for p in parameters))[0]

    def holds(self, clause: Clause, call: Call, result: object) -> bool:
        """Read the result clause R, the one clause after a query's preconditions."""
        del clause  # A query's contract has no other clause to read.
        return self.matches(call, result)

    def matches(self, call: Call, result: object) -> bool:
        """Tell whether the result follows the definition; each binding reads its own."""
        raise NotImplementedError

    def view_matches(self, view: Any) -> bool:  # noqa: ANN401  # The DTO of either view.
        """Tell whether a view gives the individual's row, characteristics and photos."""
        species, code, description, version = self.row(
            "SELECT species, code, description, version FROM individual WHERE id = ?", self.named
        )
        photos = {
            str(medium)
            for (medium,) in self.world.rows(
                "SELECT medium FROM reference_photo WHERE individual = ?", str(self.named)
            )
        }
        return (
            view.individual == self.named
            and (str(view.species), view.code, view.description, view.version)
            == (str(species), str(code), str(description), int(str(version)))
            and view.characteristics == frozenset(self.characteristics)
            and {str(photo.medium) for photo in view.photos} == photos
        )


class GetCodeProposalBinding(CatalogueQueryBinding):
    """The contract binding of get_code_proposal."""

    def arrange(self, clause: Clause) -> Call:
        """Arrange the code that the scene's individual holds."""
        del clause
        return self.call(species=self.catalogue.species, code=CODE)

    def meets_p2(self, call: Call) -> bool:
        """Read P2, the listed species, and P3, the taken code."""
        holder = self.world.rows(
            "SELECT 1 FROM individual WHERE code = ?", str(call.arguments["code"])
        )
        return self.species_listed() and bool(holder)

    def matches(self, call: Call, result: object) -> bool:
        """Read the taken code, its holder's state and the next code never used."""
        proposal: Any = result
        return (proposal.taken, proposal.held_by, proposal.proposed) == (
            call.arguments["code"],
            IndividualState.CONFIRMED,
            "Bear 2",
        )


class GetIndividualBinding(CatalogueQueryBinding):
    """The contract binding of get_individual."""

    def arrange(self, clause: Clause) -> Call:
        """Arrange the read of the scene's individual."""
        del clause
        return self.call(individual=self.named)

    def meets_p2(self, call: Call) -> bool:
        """Read P2: the individual is in the catalogue."""
        return self.in_catalogue(IndividualId(uuid.UUID(str(call.arguments["individual"]))))

    def matches(self, call: Call, result: object) -> bool:
        """Read the view against the individual's rows."""
        del call
        return self.view_matches(result)


class GetIndividualByCodeBinding(CatalogueQueryBinding):
    """The contract binding of get_individual_by_code."""

    def arrange(self, clause: Clause) -> Call:
        """Arrange the search for the scene's code."""
        del clause
        return self.call(species=self.catalogue.species, code=CODE)

    def meets_p2(self, call: Call) -> bool:
        """Read P2, the listed species, and P3, an individual of it with the code."""
        found = self.world.rows(
            "SELECT 1 FROM individual WHERE species = ? AND code = ?",
            str(call.arguments["species"]),
            str(call.arguments["code"]),
        )
        return self.species_listed() and bool(found)

    def matches(self, call: Call, result: object) -> bool:
        """Read the view against the individual's rows."""
        del call
        return self.view_matches(result)


class GetIndividualDetailBinding(GetIndividualBinding):
    """The contract binding of get_individual_detail."""

    def arrange(self, clause: Clause) -> Call:
        """Arrange one sighting and one sequence whose answer names it before it is Final."""
        sighting(self.world, self.named)
        answered(self.world, self.named)
        return super().arrange(clause)

    def matches(self, call: Call, result: object) -> bool:
        """Read the view, the sighting, the pending sequence and the flanks without a photo."""
        del call
        detail: Any = result
        (track,) = self.row("SELECT id FROM track WHERE individual = ?", self.named)
        return (
            self.view_matches(detail.view)
            and [str(s.track) for s in detail.sightings] == [str(track)]
            and detail.sightings[0].station == "EST07"
            and detail.sequences_with_pending_answers == 1
            and detail.flanks_without_photo == frozenset()
        )


class GetIndividualRemovalBinding(GetIndividualBinding):
    """The contract binding of get_individual_removal."""

    def arrange(self, clause: Clause) -> Call:
        """Delete the individual after its animal's species was corrected."""
        other = str(uuid.uuid4())
        track, sequence = sighting(self.world, self.named)
        with self.world.own.transaction() as connection:
            connection.execute("UPDATE track SET individual = NULL WHERE id = ?", (str(track),))
        answered(self.world, self.named, track=track, sequence=sequence, counted=False)
        final_species(self.world, track, sequence, other)
        self.world.service.delete_individual(EXPERT, self.named)
        return super().arrange(clause)

    def meets_p2(self, call: Call) -> bool:
        """Read P2: the individual was deleted."""
        return bool(
            self.world.rows(
                "SELECT 1 FROM individual WHERE id = ? AND deleted_at IS NOT NULL",
                str(call.arguments["individual"]),
            )
        )

    def matches(self, call: Call, result: object) -> bool:
        """Read the code that stays and the mark of the corrected species."""
        del call
        removal: Any = result
        return (removal.code, removal.species_corrected) == (CODE, True)


class GetIndividualUseBinding(GetIndividualBinding):
    """The contract binding of get_individual_use."""

    def arrange(self, clause: Clause) -> Call:
        """Arrange one sighting and one counting answer."""
        sighting(self.world, self.named)
        answered(self.world, self.named)
        return super().arrange(clause)

    def matches(self, call: Call, result: object) -> bool:
        """Read the two counts."""
        del call
        use: Any = result
        return (use.sightings, use.answers_that_count) == (1, 1)


class GetMergeRefusalBinding(CatalogueQueryBinding):
    """The contract binding of get_merge_refusal."""

    def arrange(self, clause: Clause) -> Call:
        """Arrange two individuals seen on two tracks of one sequence."""
        del clause
        other = self.catalogue.individual(self.catalogue.draft("Bear 2"))
        _, self.sequence = sighting(self.world, self.named)
        second, _ = sighting(self.world, other)
        with self.world.own.transaction() as connection:
            connection.execute(
                "UPDATE track SET sequence = ? WHERE id = ?", (str(self.sequence), str(second))
            )
        return self.call(
            merge=IndividualMerge(
                kept=self.named, absorbed=other, characteristics=frozenset(), description=""
            )
        )

    def meets_p2(self, call: Call) -> bool:
        """Read P2: both individuals exist."""
        merge: Any = call.arguments["merge"]
        return all(
            self.world.rows("SELECT 1 FROM individual WHERE id = ?", str(each))
            for each in (merge.kept, merge.absorbed)
        )

    def matches(self, call: Call, result: object) -> bool:
        """Read the reason and the sequence in which the two appear together."""
        del call
        refusal: Any = result
        return (refusal.reason, refusal.sequence) == (
            MergeRefusalReason.TOGETHER_IN_ONE_SEQUENCE,
            self.sequence,
        )


class ListCharacteristicsBinding(CatalogueQueryBinding):
    """The contract binding of list_characteristics."""

    def arrange(self, clause: Clause) -> Call:
        """Add a characteristic of another species, which the list leaves out."""
        del clause
        other = Catalogue(self.world)
        with self.world.own.transaction() as connection:
            connection.execute(
                "UPDATE species SET rank = ? WHERE id = ?",
                (TaxonRank.SPECIES.value, str(other.species)),
            )
        other.characteristic("torn ear")
        return self.call(species=self.catalogue.species)

    def meets_p2(self, call: Call) -> bool:
        """Read P2: the species is on the list."""
        del call
        return self.species_listed()

    def matches(self, call: Call, result: object) -> bool:
        """Read the species' list with its wording."""
        del call
        listed: Any = result
        return [(c.characteristic, c.wording) for c in listed] == [
            (self.characteristics[0], WORDING)
        ]


class ListIndividualsBinding(CatalogueQueryBinding):
    """The contract binding of list_individuals."""

    def arrange(self, clause: Clause) -> Call:
        """Add an individual without the characteristic, which the narrowing leaves out."""
        del clause
        self.catalogue.individual(self.catalogue.draft("Bear 2"))
        sighting(self.world, self.named)
        return self.call(
            species=self.catalogue.species, characteristics=frozenset(self.characteristics)
        )

    def meets_p2(self, call: Call) -> bool:
        """Read P2, the listed species, and P3, characteristics of its list."""
        chosen: Any = call.arguments["characteristics"]
        return self.species_listed() and self.of_species(chosen)

    def matches(self, call: Call, result: object) -> bool:
        """Read the one individual left, with its code, best photo and sightings."""
        del call
        summaries: Any = result
        return len(summaries) == 1 and (
            summaries[0].individual,
            summaries[0].code,
            summaries[0].characteristics,
            summaries[0].sightings,
            summaries[0].best_photo is not None,
        ) == (self.named, CODE, frozenset(self.characteristics), 1, True)


class ListMergesBinding(GetIndividualBinding):
    """The contract binding of list_merges."""

    def arrange(self, clause: Clause) -> Call:
        """Merge a second individual into the scene's one."""
        other = self.catalogue.individual(self.catalogue.draft("Bear 2"))
        self.world.service.merge_individuals(
            EXPERT,
            IndividualMerge(
                kept=self.named, absorbed=other, characteristics=frozenset(), description=""
            ),
        )
        return super().arrange(clause)

    def matches(self, call: Call, result: object) -> bool:
        """Read the merge in force, its codes and its author."""
        del call
        merges: Any = result
        (merge,) = self.row("SELECT id FROM merge")
        return [(str(m.merge), m.kept, m.absorbed, m.made_by) for m in merges] == [
            (str(merge), CODE, "Bear 2", str(EXPERT))
        ]


class ListMergedIndividualsBinding(CatalogueQueryBinding):
    """The contract binding of list_merged_individuals."""

    def arrange(self, clause: Clause) -> Call:
        """Merge a second individual, then undo the merge."""
        del clause
        other = self.catalogue.individual(self.catalogue.draft("Bear 2"))
        self.world.service.merge_individuals(
            EXPERT,
            IndividualMerge(
                kept=self.named, absorbed=other, characteristics=frozenset(), description=""
            ),
        )
        (merge,) = self.row("SELECT id FROM merge")
        merge_id = MergeId(uuid.UUID(str(merge)))
        self.world.service.undo_merge(EXPERT, merge_id)
        return self.call(merge=merge_id)

    def meets_p2(self, call: Call) -> bool:
        """Read P2, the merge exists, and P3, it was undone."""
        return bool(
            self.world.rows(
                "SELECT 1 FROM merge WHERE id = ? AND undone_at IS NOT NULL",
                str(call.arguments["merge"]),
            )
        )

    def matches(self, call: Call, result: object) -> bool:
        """Read both individuals, each with its own code and photos again."""
        del call
        details: Any = result
        return [(d.view.code, len(d.view.photos)) for d in details] == [(CODE, 2), ("Bear 2", 0)]
