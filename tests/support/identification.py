"""An expert's review batch whose animal has its species settled, for identifying individuals.

The scene takes the review batch of tests/support/review_answers.py and turns its doubtful field
into the individual field. It seeds what no record gives yet: the animal's species field, Final
on a species identified individually, and a second animal on the same sequence. The invented
species, codes and files follow tests/support/catalogue.py (D-1082, C32 of D-1070).
"""

import itertools
import uuid
from collections.abc import Iterable
from dataclasses import dataclass
from typing import Self

from pacha.shared_kernel.dtos import IndividualAnswer, IndividualMerge, PhotoUpload, ViewFlank
from pacha.shared_kernel.enumerations import (
    BoxKind,
    FieldKind,
    FieldReaders,
    Flank,
    IndividualAnswerKind,
)
from pacha.shared_kernel.identifiers import (
    CharacteristicId,
    FieldOfASequenceId,
    IndividualId,
    MediaId,
    ObservationFieldId,
    PersonId,
    SequenceId,
    SpeciesId,
    TrackId,
)
from tests.support.annotation import SEEDED_ARRIVAL, PartitionWorld
from tests.support.catalogue import EXPERT, Catalogue, give_species
from tests.support.review_answers import ReviewScene


@dataclass
class IdentificationScene:  # pylint: disable=too-many-instance-attributes  # One scene of the use case.
    """The expert's review batch, taken, with a Final species and a catalogue to name.

    Attributes:
        review: The taken review batch, whose doubtful field is the individual field.
        catalogue: The species identified individually, and the individuals of its catalogue.
        species_field: The observation field of the species.
        second_track: The track of a second animal of the same sequence.
    """

    review: ReviewScene
    catalogue: Catalogue
    species_field: ObservationFieldId
    second_track: TrackId

    @classmethod
    def take(cls, world: PartitionWorld, review: ReviewScene | None = None) -> Self:
        """Take the review batch and seed the animals' species fields.

        Args:
            world: A fresh world.
            review: A review batch that the caller took; a batch of one doubtful field when None.

        Returns:
            The scene.
        """
        review = review or ReviewScene.take(world, doubts=1)
        catalogue = Catalogue(world)
        species_field = ObservationFieldId(uuid.uuid4())
        world.give_field(species_field, FieldReaders.EVERY_MEMBER)
        second = review.add_animal()
        with world.own.transaction() as connection:
            for field, kind in (
                (review.observation_field, FieldKind.INDIVIDUAL),
                (species_field, FieldKind.SPECIES),
            ):
                connection.execute(
                    "UPDATE observation_field SET kind = ? WHERE id = ?", (kind.value, str(field))
                )
        (found,) = world.rows(_TRACK, str(second))
        scene = cls(review, catalogue, species_field, TrackId(uuid.UUID(str(found[0]))))
        scene.settle_species(review.track)
        return scene

    @property
    def world(self) -> PartitionWorld:
        """The wired module."""
        return self.review.world

    @property
    def expert(self) -> PersonId:
        """The expert who holds the review batch."""
        return self.review.expert

    @property
    def track(self) -> TrackId:
        """The track of the first animal."""
        return self.review.track

    @property
    def sequence(self) -> SequenceId:
        """The sequence of both animals."""
        return self.review.sequence

    @property
    def views(self) -> tuple[MediaId, MediaId]:
        """The two media of the sequence."""
        return self.review.media

    def film(self, media: Iterable[MediaId], *, track: TrackId | None = None) -> None:
        """Place a detected box of an animal on each medium, which makes the medium a view of it.

        Args:
            media: The media that show the animal.
            track: The animal's track; the first animal's when None.
        """
        with self.world.own.transaction() as connection:
            connection.executemany(
                "INSERT INTO bounding_box (id, box, kind, score, instant, medium, observation,"
                " track) VALUES (?, '[0.1,0.2,0.3,0.4]', ?, 0.9, NULL, ?, ?, ?)",
                [
                    (
                        str(uuid.uuid4()),
                        BoxKind.DETECTED.value,
                        str(medium),
                        str(uuid.uuid4()),
                        str(track or self.track),
                    )
                    for medium in media
                ],
            )

    def settle_species(self, track: TrackId, *, species: SpeciesId | None = None) -> None:
        """Make the species field of a track Final on a species, as the consensus rule would.

        The consensus rule derives the state again whenever a record touches the field, so a test
        that lands records calls this again once they have landed.

        Args:
            track: The animal's track.
            species: The species it settled on; the scene's species when None.
        """
        row = self.world.rows(
            "SELECT id FROM field_of_a_sequence WHERE field = ? AND track = ?",
            str(self.species_field),
            str(track),
        )
        found = (
            FieldOfASequenceId(uuid.uuid4())
            if not row
            else FieldOfASequenceId(uuid.UUID(str(row[0][0])))
        )
        with self.world.own.transaction() as connection:
            if not row:
                connection.execute(
                    "INSERT INTO field_of_a_sequence (id, state, lead, answers_still_needed,"
                    " needs_another_expert, final_under_waiver, names_sensitive_species,"
                    " disputed_blank, refused, arrived_at, sequence, shown_by, field, track)"
                    " VALUES (?, 'Open', 0.0, 0, 0, 0, 0, 0, 0, ?, ?, '[]', ?, ?)",
                    (
                        str(found),
                        SEEDED_ARRIVAL,
                        str(self.sequence),
                        str(self.species_field),
                        str(track),
                    ),
                )
            connection.execute(
                "UPDATE field_of_a_sequence SET state = 'Final' WHERE id = ?", (str(found),)
            )
            connection.execute(
                "DELETE FROM field_of_a_sequence_final_values WHERE field_of_a_sequence = ?",
                (str(found),),
            )
            connection.execute(
                "INSERT INTO field_of_a_sequence_final_values (field_of_a_sequence, field_value)"
                " VALUES (?, ?)",
                (str(found), str(species or self.catalogue.species)),
            )

    def reopen_species(self, track: TrackId) -> None:
        """Make the species field of a track Open again, as it is while its answers disagree.

        Args:
            track: The animal's track.
        """
        with self.world.own.transaction() as connection:
            connection.execute(
                "UPDATE field_of_a_sequence SET state = 'Open' WHERE track = ? AND field = ?",
                (str(track), str(self.species_field)),
            )

    def another_species(self) -> SpeciesId:
        """Add a second species identified individually and give its identifier."""
        species = SpeciesId(uuid.uuid4())
        give_species(self.world.own, species)
        return species

    def individual(self, code: str, *, flanks: tuple[PhotoUpload, ...] = ()) -> IndividualId:
        """Save a new individual of the scene's species through the service.

        Args:
            code: Its code.
            flanks: Its reference photos.

        Returns:
            Its identifier.
        """
        return self.catalogue.individual(self.catalogue.draft(code, photos=flanks))

    def name(
        self,
        kind: IndividualAnswerKind,
        individual: IndividualId | None = None,
        views: Iterable[MediaId] = (),
    ) -> IndividualAnswer:
        """Make the answer an expert gives.

        Args:
            kind: What she answers.
            individual: The catalogue individual she names, if she does.
            views: The views she picks, whose flanks she marks as left and right in turn.

        Returns:
            The answer.
        """
        picked = tuple(views)
        return IndividualAnswer(
            kind=kind, individual=individual, views=frozenset(picked), flanks=marked_in_turn(picked)
        )

    def answer(self, individual: IndividualId, *, track: TrackId | None = None) -> None:
        """Answer that the animal is an individual of the catalogue, through the service.

        Args:
            individual: The individual she names.
            track: The animal's track; the first animal's when None.
        """
        self.world.service.record_individual_answer(
            self.expert,
            track or self.track,
            self.name(IndividualAnswerKind.CATALOGUE_INDIVIDUAL, individual),
        )

    def appear(self, individual: IndividualId, track: TrackId) -> None:
        """Seed a sighting: a track whose individual field became Final on the individual.

        Args:
            individual: The individual seen.
            track: The animal's track, which the scene seeded.
        """
        with self.world.own.transaction() as connection:
            connection.execute(
                "UPDATE track SET individual = ? WHERE id = ?", (str(individual), str(track))
            )

    def named_by_answer(
        self, individual: IndividualId, track: TrackId, *, counted: bool = True
    ) -> None:
        """Seed her answer that names the individual on a track of the scene's sequence.

        The field stays as the scene left it, since the answer is no more than a row that the
        merge's rule reads (UC-49 E4).

        Args:
            individual: The individual she named.
            track: The animal's track, which the scene seeded.
            counted: Whether the answer still counts; False for one whose species field moved on
                (UC-48 E2).
        """
        answer = uuid.uuid4()
        (row,) = self.world.rows(
            "SELECT id FROM field_of_a_sequence WHERE track = ? AND field = ?",
            str(track),
            str(self.review.observation_field),
        )
        with self.world.own.transaction() as connection:
            connection.execute(
                "INSERT INTO observation (id, classification_method, classification_timestamp,"
                " arrived_at, number_value, sequence, field_of_a_sequence, named_individual)"
                " VALUES (?, 'human', '2030-01-01T00:00:00.000000+00:00',"
                " '2030-01-01T00:00:00.000000+00:00', NULL, ?, ?, ?)",
                (str(answer), str(self.sequence), row[0], str(individual)),
            )
            connection.execute(
                "INSERT INTO answer (id, answer_kind, flagged, time_estimated, counted,"
                " accepted_proposal, locked, not_blind, blanked, state, classified_by,"
                " picked_views, accepted_from)"
                " VALUES (?, 'value', 0, 0, ?, 0, 0, 0, 0, 'Current', ?, '[]', '[]')",
                (str(answer), int(counted), str(self.expert)),
            )

    def answered_elsewhere(self, individual: IndividualId) -> None:
        """Seed her current answer that names the individual on a track of another sequence.

        Args:
            individual: The individual she named there.
        """
        sequence, track, answer = SequenceId(uuid.uuid4()), uuid.uuid4(), uuid.uuid4()
        self.world.give_field_of_a_sequence(sequence, self.review.observation_field)
        (row,) = self.world.rows(
            "SELECT id FROM field_of_a_sequence WHERE sequence = ?", str(sequence)
        )
        with self.world.own.transaction() as connection:
            connection.execute(
                "INSERT INTO track (id, number, kind, origin, sequence, individual)"
                " VALUES (?, 1, 'Animal', 'Annotator', ?, NULL)",
                (str(track), str(sequence)),
            )
            connection.execute(
                "UPDATE field_of_a_sequence SET track = ? WHERE id = ?", (str(track), row[0])
            )
            connection.execute(
                "INSERT INTO observation (id, classification_method, classification_timestamp,"
                " arrived_at, number_value, sequence, field_of_a_sequence, named_individual)"
                " VALUES (?, 'human', '2030-01-01T00:00:00.000000+00:00', NULL, NULL, ?, ?, ?)",
                (str(answer), str(sequence), row[0], str(individual)),
            )
            connection.execute(
                "INSERT INTO answer (id, answer_kind, flagged, time_estimated, counted,"
                " accepted_proposal, locked, not_blind, blanked, state, classified_by,"
                " picked_views, accepted_from)"
                " VALUES (?, 'value', 0, 0, 0, 0, 0, 0, 0, 'Current', ?, '[]', '[]')",
                (str(answer), str(self.expert)),
            )

    def merge(
        self,
        kept: IndividualId,
        absorbed: IndividualId,
        *,
        characteristics: frozenset[CharacteristicId] = frozenset(),
        description: str = "",
    ) -> None:
        """Merge two individuals through the service, as an expert does.

        Args:
            kept: The individual whose code stays.
            absorbed: The individual that joins it.
            characteristics: The characteristics she keeps.
            description: The description she keeps; empty keeps the one the individual has.
        """
        self.world.service.merge_individuals(
            EXPERT,
            IndividualMerge(
                kept=kept,
                absorbed=absorbed,
                characteristics=characteristics,
                description=description,
            ),
        )


_TRACK = "SELECT track FROM field_of_a_sequence WHERE id = ?"


def marked_in_turn(views: Iterable[MediaId]) -> frozenset[ViewFlank]:
    """Mark the views of an animal as left and right in turn, the first one as left.

    Args:
        views: The views.

    Returns:
        One mark for each view.
    """
    return frozenset(
        ViewFlank(medium=view, flank=flank)
        for view, flank in zip(views, itertools.cycle((Flank.LEFT, Flank.RIGHT)), strict=False)
    )


def left_and_right() -> tuple[PhotoUpload, PhotoUpload]:
    """Give one invented photo of each flank."""
    return (
        PhotoUpload(file="left-flank.jpg", flank=Flank.LEFT),
        PhotoUpload(file="right-flank.jpg", flank=Flank.RIGHT),
    )
