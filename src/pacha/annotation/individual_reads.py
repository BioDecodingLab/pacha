"""The reads behind the individual pick of an animal: its species, the known individuals, sightings.

An annotator names the individual of an animal whose species the organisation tells apart
(UC-02 V15). The reads take Annotation's own file, change nothing and give plain rows; the service
adds the file states that Media holds and the stations that the Field register holds (D-1057).
"""

import json
import sqlite3
import uuid
from dataclasses import dataclass

from pacha.annotation import domain
from pacha.shared_kernel.enumerations import AnswerState, FieldKind, Flank, IndividualState
from pacha.shared_kernel.identifiers import (
    CharacteristicId,
    IndividualId,
    MediaId,
    PersonId,
    SequenceId,
    SpeciesId,
    TrackId,
)

# Her latest current answer on the species field of the track, whose value is a species of the
# organisation's list (UC-02 V15.1). A discarded answer counts as no answer (D-521).
_SPECIES_ANSWERED = (
    "SELECT v.field_value FROM answer a JOIN observation o ON o.id = a.id"
    " JOIN field_of_a_sequence s ON s.id = o.field_of_a_sequence"
    " JOIN observation_field f ON f.id = s.field JOIN observation_values v ON v.observation = a.id"
    " WHERE a.classified_by = ? AND s.track = ? AND f.kind = ? AND a.state = ?"
    " AND a.id NOT IN (SELECT answer FROM discard_discarded_answers)"
    " ORDER BY o.classification_timestamp DESC, a.id DESC LIMIT 1"
)
_CONFIRMED_OF_A_SPECIES = (
    "SELECT id, code FROM individual WHERE species = ? AND state = ? AND deleted_at IS NULL"
    " AND id NOT IN (SELECT absorbed FROM merge WHERE undone_at IS NULL) ORDER BY code, id"
)
# A sighting of an individual is a track that names it; a track that a join or a give ended is no
# animal any more (UC-02 V7.4). Every read of sightings goes through this one statement, so two
# readers never disagree on which tracks count.
_SIGHTINGS_OF = (
    "SELECT t.sequence FROM track t WHERE t.individual = ?"
    " AND t.id NOT IN (SELECT removed FROM removal_record)"
)


@dataclass(frozen=True, slots=True)
class KnownIndividual:
    """One confirmed individual of a species, as the catalogue keeps it.

    Attributes:
        individual: The individual.
        code: Its code, or None before it has one.
        characteristics: Each characteristic with the wording it shows in its original language.
        photos: The medium and the flank of each reference photo, the best one first.
        sightings: The sequences where a track names the individual, each once.
    """

    individual: IndividualId
    code: str | None
    characteristics: tuple[tuple[CharacteristicId, str], ...]
    photos: tuple[tuple[MediaId, Flank], ...]
    sightings: tuple[SequenceId, ...]


class IndividualReads:
    """Reads the species of an animal and the individuals of that species."""

    def __init__(self, connection: sqlite3.Connection) -> None:
        """Keep the connection to Annotation's own file.

        Args:
            connection: The connection, open for reading.
        """
        self._connection = connection

    def species_answered(self, annotator: PersonId, track: TrackId) -> SpeciesId | None:
        """Read the species that her current answer gives the animal.

        Args:
            annotator: The annotator.
            track: The animal's track.

        Returns:
            The species, or None when she has not answered the species field of the track.
        """
        row = self._connection.execute(
            _SPECIES_ANSWERED,
            (str(annotator), str(track), FieldKind.SPECIES.value, AnswerState.CURRENT.value),
        ).fetchone()
        return None if row is None else SpeciesId(uuid.UUID(str(row[0])))

    def identified_individually(self, species: SpeciesId) -> bool:
        """Tell whether the organisation tells the animals of the species apart (UC-02 V15).

        Args:
            species: The species.

        Returns:
            True when its animals are identified as individuals.
        """
        row = self._connection.execute(
            "SELECT identified_individually FROM species WHERE id = ?", (str(species),)
        ).fetchone()
        return row is not None and bool(row[0])

    def confirmed_of(self, species: SpeciesId) -> list[KnownIndividual]:
        """Read the confirmed individuals of a species, with what the pick shows of each.

        A merged individual and a deleted one stay out, since the catalogue offers neither.

        Args:
            species: The species.

        Returns:
            One entry for each individual, in the order of their codes.
        """
        rows = self._connection.execute(
            _CONFIRMED_OF_A_SPECIES, (str(species), IndividualState.CONFIRMED.value)
        ).fetchall()
        return [
            KnownIndividual(
                individual=IndividualId(uuid.UUID(str(individual))),
                code=None if code is None else str(code),
                characteristics=self._characteristics(str(individual)),
                photos=self._photos(str(individual)),
                sightings=tuple(self.sightings_of(IndividualId(uuid.UUID(str(individual))))),
            )
            for individual, code in rows
        ]

    def sightings_of(self, individual: IndividualId) -> list[SequenceId]:
        """Read the sequences where a track names the individual.

        Args:
            individual: The individual.

        Returns:
            The sequences, each once, in no set order, since the contract names none (UC-02 V15.1).
        """
        found = [
            SequenceId(uuid.UUID(str(sequence)))
            for (sequence,) in self._connection.execute(_SIGHTINGS_OF, (str(individual),))
        ]
        return list(dict.fromkeys(found))

    def _characteristics(self, individual: str) -> tuple[tuple[CharacteristicId, str], ...]:
        rows = self._connection.execute(
            "SELECT c.id, c.wording FROM individual_characteristics x"
            " JOIN characteristic c ON c.id = x.characteristic WHERE x.individual = ?"
            " ORDER BY c.id",
            (individual,),
        ).fetchall()
        return tuple(
            (
                CharacteristicId(uuid.UUID(str(identifier))),
                domain.wording_from_json(json.loads(str(wording))).original,
            )
            for identifier, wording in rows
        )

    def _photos(self, individual: str) -> tuple[tuple[MediaId, Flank], ...]:
        rows = self._connection.execute(
            "SELECT medium, flank FROM reference_photo WHERE individual = ?"
            " ORDER BY best DESC, added_at, id",
            (individual,),
        ).fetchall()
        return tuple((MediaId(uuid.UUID(str(medium))), Flank(str(flank))) for medium, flank in rows)
