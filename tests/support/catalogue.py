"""A catalogue of individuals for Annotation's tests: a species, its list and its individuals.

The catalogue lives in the world of tests/support/annotation.py, whose service writes records
through the real outbox and whose subscriber derives the rows (D-1056). The species, the codes
and the files here are invented (D-1082, C32 of D-1070).
"""

import uuid
from dataclasses import dataclass, field
from typing import Final

from pacha.shared_kernel.dtos import IndividualChange, IndividualDraft, PhotoUpload
from pacha.shared_kernel.enumerations import Flank, TaxonRank
from pacha.shared_kernel.files import OwnFile
from pacha.shared_kernel.identifiers import (
    CharacteristicId,
    IndividualId,
    MediaId,
    PersonId,
    SpeciesId,
)
from pacha.shared_kernel.records import Record
from tests.support.annotation import PartitionWorld

EXPERT: Final = PersonId(uuid.UUID(int=41))
RIVAL_EXPERT: Final = PersonId(uuid.UUID(int=42))


def both_flanks() -> tuple[PhotoUpload, ...]:
    """Give one invented photo of each flank, as an expert brings them from earlier files."""
    return (
        PhotoUpload(file="left-flank.jpg", flank=Flank.LEFT),
        PhotoUpload(file="right-flank.jpg", flank=Flank.RIGHT),
    )


def give_species(own: OwnFile, species: SpeciesId) -> None:
    """Add an invented species identified individually, which no record of this task gives.

    Args:
        own: Annotation's own file.
        species: The species' identifier.
    """
    with own.transaction() as connection:
        connection.execute(
            "INSERT INTO species (id, scientific_name, rank, feeding_guild, sensitive,"
            ' identified_individually, taxonomic_group, "group")'
            " VALUES (?, 'Ursus inventus', ?, NULL, 0, 1, NULL, NULL)",
            (str(species), TaxonRank.SPECIES.value),
        )


@dataclass
class Catalogue:
    """One species identified individually, with the acts an expert makes on its catalogue.

    Attributes:
        world: The wired module.
        species: The species, invented and identified individually.
    """

    world: PartitionWorld
    species: SpeciesId = field(default_factory=lambda: SpeciesId(uuid.uuid4()))

    def __post_init__(self) -> None:
        """Give the module its species, as the species list of UC-37 would."""
        give_species(self.world.own, self.species)

    def characteristic(self, wording: str, *, expert: PersonId = EXPERT) -> CharacteristicId:
        """Add a characteristic to the species' list through the service.

        Args:
            wording: Its wording.
            expert: The expert who adds it.

        Returns:
            Its identifier, read back from the row the subscriber wrote.
        """
        self.world.service.create_characteristic(expert, self.species, wording)
        return CharacteristicId(uuid.UUID(str(self.last_record().identifier)))

    def draft(
        self,
        code: str,
        *,
        characteristics: frozenset[CharacteristicId] = frozenset(),
        description: str = "a pale band on its chest",
        photos: tuple[PhotoUpload, ...] = (),
    ) -> IndividualDraft:
        """Make the draft of a new individual of the species.

        Args:
            code: Its code.
            characteristics: The characteristics it carries.
            description: The description of its marks.
            photos: Its reference photos.

        Returns:
            The draft.
        """
        return IndividualDraft(
            species=self.species,
            code=code,
            characteristics=characteristics,
            description=description,
            photos=photos,
        )

    def individual(self, draft: IndividualDraft, *, expert: PersonId = EXPERT) -> IndividualId:
        """Save a new individual through the service.

        Args:
            draft: Its draft.
            expert: The expert who saves it.

        Returns:
            Its identifier, read from the act's first record.
        """
        self.world.service.create_individual(expert, draft)
        return IndividualId(uuid.UUID(str(self.world.outbox.appended[-1][0].identifier)))

    def change(  # noqa: PLR0913  # pylint: disable=too-many-arguments  # A change has these parts.
        self,
        individual: IndividualId,
        *,
        photos: tuple[PhotoUpload, ...] = (),
        replaced: frozenset[MediaId] = frozenset(),
        best: MediaId | None = None,
        characteristics: frozenset[CharacteristicId] | None = None,
        description: str | None = None,
    ) -> IndividualChange:
        """Make a change of an individual over the version that the catalogue shows now.

        Args:
            individual: The individual.
            photos: The photos she adds.
            replaced: The media of the photos she replaces.
            best: The medium of the photo she marks best, or None.
            characteristics: The characteristics she chose now, or None.
            description: The corrected description, or None.

        Returns:
            The change.
        """
        return IndividualChange(
            individual=individual,
            based_on_version=self.version_of(individual),
            photos=photos,
            replaced=replaced,
            best=best,
            characteristics=characteristics,
            description=description,
        )

    def version_of(self, individual: IndividualId) -> int:
        """Read the number of the version that the catalogue shows.

        Args:
            individual: The individual.

        Returns:
            The number.
        """
        rows = self.world.rows("SELECT version FROM individual WHERE id = ?", str(individual))
        return int(str(rows[0][0]))

    def photos_of(self, individual: IndividualId) -> list[tuple[str, str, int, str]]:
        """Read the photos of an individual: identifier, flank, best mark and medium.

        Args:
            individual: The individual.

        Returns:
            The photos, by flank then identifier.
        """
        return [
            (str(row[0]), str(row[1]), int(str(row[2])), str(row[3]))
            for row in self.world.rows(
                "SELECT id, flank, best, medium FROM reference_photo WHERE individual = ?"
                " ORDER BY flank, id",
                str(individual),
            )
        ]

    def medium_of(self, individual: IndividualId, flank: Flank) -> MediaId:
        """Read the medium of an individual's first photo of a flank.

        Args:
            individual: The individual.
            flank: The flank.

        Returns:
            The medium.
        """
        found = [p for p in self.photos_of(individual) if p[1] == flank.value]
        return MediaId(uuid.UUID(found[0][3]))

    def sighting(self, individual: IndividualId) -> None:
        """Make a track of a sequence name the individual, as a Final individual field does.

        Args:
            individual: The individual seen.
        """
        with self.world.own.transaction() as connection:
            connection.execute(
                "INSERT INTO track (id, number, kind, origin, sequence, individual)"
                " VALUES (?, 1, 'Animal', 'Annotator', ?, ?)",
                (str(uuid.uuid4()), str(uuid.uuid4()), str(individual)),
            )

    def answer(
        self,
        individual: IndividualId,
        *,
        counted: bool,
        arrived_at: str | None,
        answer: uuid.UUID | None = None,
    ) -> None:
        """Add an answer that names the individual, as the answer's own task will write it.

        Args:
            individual: The individual it names.
            counted: Whether the answer still counts (D-286).
            arrived_at: The arrival of its record, or None while it waits in the outbox.
            answer: Its identifier, so that two computers can hold the same answer.
        """
        identifier = str(answer or uuid.uuid4())
        with self.world.own.transaction() as connection:
            connection.execute(
                "INSERT INTO observation (id, classification_method, classification_timestamp,"
                " arrived_at, number_value, sequence, field_of_a_sequence, named_individual)"
                " VALUES (?, 'human', '2030-01-01T00:00:00.000000+00:00', ?, NULL, ?, ?, ?)",
                (
                    identifier,
                    arrived_at,
                    str(uuid.UUID(int=91)),
                    str(uuid.UUID(int=92)),
                    str(individual),
                ),
            )
            connection.execute(
                "INSERT INTO answer (id, answer_kind, flagged, time_estimated, counted,"
                " accepted_proposal, locked, not_blind, blanked, state, classified_by,"
                " picked_views, accepted_from)"
                " VALUES (?, 'Animal', 0, 0, ?, 0, 0, 0, 0, 'Saved', ?, '[]', '[]')",
                (identifier, int(counted), str(EXPERT)),
            )

    def last_record(self) -> Record:
        """Give the last record of the last act the service wrote."""
        return self.world.outbox.appended[-1][-1]
