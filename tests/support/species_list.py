"""An organisation with two invented species, which an expert lists one by one.

The tests of the list of species identified individually share this scene: a founded
organisation, whose species field holds two species that no one has listed yet (D-284). The
species come from records, as every species does, so a replay of the records gives them back.
"""

from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path
from typing import Self

from pacha.annotation.field_reads import FieldReads
from pacha.shared_kernel.dtos import ObservationFieldChange
from pacha.shared_kernel.identifiers import FieldValueId, ObservationFieldId, PersonId
from pacha.shared_kernel.records import Record
from tests.support.field_update_contract import change
from tests.support.fields import EXPERT, FieldScene
from tests.support.value_replacement_contract import species_draft

BEAR = "Oso andino"
CAT = "Tigrillo"


def listing(
    *, joining: tuple[FieldValueId, ...] = (), leaving: tuple[FieldValueId, ...] = ()
) -> ObservationFieldChange:
    """Make a change of the species field that only moves species onto or off the list.

    Args:
        joining: The species that join the list.
        leaving: The species that leave it.

    Returns:
        The change.
    """
    return change().model_copy(
        update={
            "species_joining_list": frozenset(joining),
            "species_leaving_list": frozenset(leaving),
        }
    )


@dataclass(frozen=True)
class SpeciesList:
    """One computer whose species field holds two species that no one has listed.

    Attributes:
        scene: The founded organisation with its expert and its coordinator.
        species_field: The species field, which PACHA gave the organisation.
        bear: The first species.
        cat: The second species.
    """

    scene: FieldScene
    species_field: ObservationFieldId
    bear: FieldValueId
    cat: FieldValueId

    @classmethod
    def seeded(cls, scene: FieldScene) -> Self:
        """Add the two species to the species field through the service.

        Args:
            scene: The founded organisation.

        Returns:
            The list, with no species on it.
        """
        species_field = scene.field_named("Especie")
        scene.world.service.update_observation_field(
            EXPERT,
            species_field,
            change(
                added=(
                    species_draft(BEAR, "Tremarctos ornatus"),
                    species_draft(CAT, "Leopardus tigrinus"),
                )
            ),
        )
        reading = FieldReads(scene.world.own.connection).find(species_field)
        assert reading is not None
        identifiers = {each.name.original: each.id for each in reading.values}
        return cls(scene, species_field, identifiers[BEAR], identifiers[CAT])

    def move(
        self,
        *,
        joining: tuple[FieldValueId, ...] = (),
        leaving: tuple[FieldValueId, ...] = (),
        member: PersonId = EXPERT,
    ) -> list[Record]:
        """Save a change of the list and give the records that it wrote.

        Args:
            joining: The species that join the list.
            leaving: The species that leave it.
            member: Who saves the change.

        Returns:
            The records of the act; none when the change changes nothing.
        """
        before = len(self.scene.world.outbox.appended)
        self.scene.world.service.update_observation_field(
            member, self.species_field, listing(joining=joining, leaving=leaving)
        )
        return self.scene.acts_from(before)

    def listed(self) -> set[str]:
        """Give the names of the species that the module's rows put on the list."""
        return {
            str(name)
            for (name,) in self.scene.world.rows(
                "SELECT json_extract(v.name, '$.original') FROM species s"
                " JOIN field_value v ON v.id = s.id WHERE s.identified_individually = 1"
            )
        }

    def individual_fields(self) -> list[str]:
        """Give the identifier of each individual field that the rows show."""
        return [
            str(found)
            for (found,) in self.scene.world.rows(
                "SELECT id FROM observation_field WHERE kind = 'individual' ORDER BY id"
            )
        ]


@contextmanager
def species_list(folder: Path) -> Iterator[SpeciesList]:
    """Open one computer with two species and close its files at the end.

    Args:
        folder: A folder of the test's own.

    Yields:
        The list, with no species on it.
    """
    with FieldScene.open(folder) as scene:
        yield SpeciesList.seeded(scene)
